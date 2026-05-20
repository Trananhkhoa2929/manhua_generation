"""Test script for Phase 4: Batch Render"""
import requests
import time

base = 'http://localhost:8001/v1/manga'
output_base = 'http://localhost:8001'

# ══════════════════════════════════════════════
# Setup: Create project + chapter
# ══════════════════════════════════════════════
print('=== Setup: Project + Script ===')
r = requests.post(f'{base}/projects', json={'title': 'Phase 4 Test', 'style': 'manhua'})
assert r.status_code == 200, r.text
pid = r.json()['id']

test_text = """A hero stands before the dragon. He raises his sword. The dragon breathes fire."""

r = requests.post(f'{base}/projects/{pid}/script', json={
    'text': test_text, 'style': 'manhua', 'panels_per_page': 4, 'max_panels': 4, 'language': 'en'
})
assert r.status_code == 200, r.text
ch_id = r.json()['chapter_id']
n_panels = len(r.json()['panel_script']['panels'])
print(f'  Project: {pid}, Chapter: {ch_id}, Panels: {n_panels}')


# ══════════════════════════════════════════════
# Test 1: Start chapter render
# ══════════════════════════════════════════════
print('\n=== Test 1: Start chapter render ===')
r = requests.post(f'{base}/projects/{pid}/chapters/{ch_id}/render', json={'quality': 'draft'})
assert r.status_code == 200, r.text
render_res = r.json()
job_id = render_res['job_id']
print(f'  Job started: {job_id}')


# ══════════════════════════════════════════════
# Test 2: Polling render status
# ══════════════════════════════════════════════
print('\n=== Test 2: Polling render status ===')
completed = False
job = None
for i in range(15):
    r = requests.get(f'{base}/render-jobs/{job_id}')
    assert r.status_code == 200, r.text
    job = r.json()
    status = job['status']
    done = job['completed_panels']
    total = job['total_panels']
    failed = job['failed_panels']
    print(f'  [{i}] Status: {status} | Done: {done}/{total} | Failed: {failed}')
    
    if status in ['completed', 'failed', 'cancelled']:
        completed = True
        break
    time.sleep(1.5)

assert completed, "Render job didn't complete in time"
assert job['status'] == 'completed', f"Job failed: {job}"
assert job['completed_panels'] == job['total_panels'], "Not all panels completed"

# Verify all panels have output and are servable via HTTP
for p in job['panels']:
    assert p['status'] == 'done', f"Panel {p['panel_id']} not done"
    assert p['image_url'] is not None, f"Panel {p['panel_id']} missing image_url"
    assert '/mock/' not in p['image_url'], f"Panel {p['panel_id']} still has mock URL: {p['image_url']}"
    assert p['image_url'].startswith('/outputs/panels/'), f"Panel URL should start with /outputs/panels/: {p['image_url']}"
    assert p['seed'] is not None, f"Panel {p['panel_id']} missing seed"
    assert p['quality_score'] is not None, f"Panel {p['panel_id']} missing quality_score"
    
    # Verify the file is accessible via HTTP
    img_r = requests.get(f"{output_base}{p['image_url']}")
    assert img_r.status_code == 200, f"Panel image not servable: {p['image_url']} ({img_r.status_code})"
    assert len(img_r.content) > 500, f"Panel image too small: {len(img_r.content)} bytes"

print('  Job completed — all panels are real files served via /outputs/!')


# ══════════════════════════════════════════════
# Test 2.5: Error Handling
# ══════════════════════════════════════════════
print('\n=== Test 2.5: Error Handling ===')
r = requests.post(f'{base}/projects/wrong_project/chapters/{ch_id}/render', json={'quality': 'draft'})
assert r.status_code == 404, f"Should reject cross-project chapter (got {r.status_code})"
print('  Cross-project render correctly rejected')

r = requests.post(f'{base}/render-jobs/{job_id}/panels/999/rerender')
assert r.status_code == 400, "Should reject rerender of non-existent panel"
print('  Non-existent panel rerender correctly rejected')


# ══════════════════════════════════════════════
# Test 3: Rerender single panel
# ══════════════════════════════════════════════
print('\n=== Test 3: Rerender single panel ===')
panel_id = job['panels'][0]['panel_id']
old_attempt_id = job['panels'][0]['attempt_id']
old_url = job['panels'][0]['image_url']
r = requests.post(f'{base}/render-jobs/{job_id}/panels/{panel_id}/rerender')
assert r.status_code == 200, r.text
rerender_res = r.json()
print(f'  Panel {panel_id} rerender queued. Status: {rerender_res["status"]}, New Attempt: {rerender_res["attempt_id"]}')
assert rerender_res["attempt_id"] != old_attempt_id, "Attempt ID did not change"

# Poll again
for i in range(10):
    r = requests.get(f'{base}/render-jobs/{job_id}')
    job = r.json()
    panel = next(p for p in job['panels'] if p['panel_id'] == panel_id)
    print(f'  [{i}] Panel {panel_id} status: {panel["status"]}')
    if panel['status'] in ['done', 'failed']:
        break
    time.sleep(1.5)

assert panel['status'] == 'done', "Rerender failed"
assert panel['image_url'] != old_url, "Image URL should change after rerender"
img_r = requests.get(f"{output_base}{panel['image_url']}")
assert img_r.status_code == 200, "Rerendered panel image not accessible"
print(f'  Rerender completed: {panel["image_url"]}')

# ══════════════════════════════════════════════
# Test 4: Inpaint & Upscale (real file I/O)
# ══════════════════════════════════════════════
print('\n=== Test 4: Inpaint & Upscale ===')
r = requests.post(f'{base}/render-jobs/{job_id}/panels/{panel_id}/inpaint', json={
    'mask_b64': 'fake_mask',
    'fix_prompt': 'fix hands',
    'strength': 0.5
})
assert r.status_code == 200, r.text
inpaint_res = r.json()
print(f'  Inpaint output: {inpaint_res["image_url"]}')
assert "inpaint" in inpaint_res["image_url"], "Inpaint URL should contain 'inpaint'"
assert inpaint_res["image_url"].startswith("/outputs/panels/"), "Inpaint should save real file"
img_r = requests.get(f"{output_base}{inpaint_res['image_url']}")
assert img_r.status_code == 200, f"Inpainted image not servable: {inpaint_res['image_url']}"
print(f'  Inpaint file accessible: {len(img_r.content):,} bytes')

r = requests.post(f'{base}/render-jobs/{job_id}/panels/{panel_id}/upscale', json={
    'scale_factor': 2.0
})
assert r.status_code == 200, r.text
upscale_res = r.json()
print(f'  Upscale output: {upscale_res["image_url"]}')
assert "upscale" in upscale_res["image_url"], "Upscale URL should contain 'upscale'"
assert upscale_res["image_url"].startswith("/outputs/panels/"), "Upscale should save real file"
img_r = requests.get(f"{output_base}{upscale_res['image_url']}")
assert img_r.status_code == 200, f"Upscaled image not servable: {upscale_res['image_url']}"
print(f'  Upscale file accessible: {len(img_r.content):,} bytes')


# ══════════════════════════════════════════════
# Test 5: End-to-End — Phase 4 panels → Phase 5 compose
# ══════════════════════════════════════════════
print('\n=== Test 5: Phase 4 -> Phase 5 Integration ===')

# Compose using the completed render job  
r = requests.post(f'{base}/projects/{pid}/chapters/{ch_id}/compose', json={
    'render_job_id': job_id,
    'layout': 'webtoon',
    'add_bubbles': True,
    'export_format': 'jpg'
})
assert r.status_code == 200, r.text
compose = r.json()
assert compose['status'] == 'completed'
print(f'  Compose job: {compose["job_id"]}')

for page in compose['pages']:
    assert '/mock/' not in page['image_url'], "Composed page should not have mock URL"
    img_r = requests.get(f"{output_base}{page['image_url']}")
    assert img_r.status_code == 200
    assert len(img_r.content) > 1000
    print(f'  Page {page["page_number"]}: {page["width"]}x{page["height"]} — {len(img_r.content):,} bytes — {page["image_url"]}')

print(f'  Bubbles: {len(compose["bubble_placements"])}')
print(f'  Integration SUCCESS — Phase 4 panels rendered into Phase 5 composed page!')


print('\n' + '=' * 55)
print('  ALL PHASE 4 + INTEGRATION TESTS PASSED!')
print('=' * 55)
print(f'\nOpen composed page in browser:')
for page in compose['pages']:
    print(f'  {output_base}{page["image_url"]}')
