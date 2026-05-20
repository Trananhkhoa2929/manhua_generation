"""Test script for Phase 5B: Real Pillow Compositor"""
import os
import requests
import time

base = 'http://localhost:8001/v1/manga'
output_base = 'http://localhost:8001'

# ══════════════════════════════════════════════
# Setup: Create project + chapter + render job
# ══════════════════════════════════════════════
print('=== Setup: Project + Script + Render ===')
r = requests.post(f'{base}/projects', json={'title': 'Phase 5B Pillow Test', 'style': 'manhua'})
assert r.status_code == 200, r.text
pid = r.json()['id']

test_text = """A hero stands before the dragon. He raises his sword. The dragon breathes fire."""

r = requests.post(f'{base}/projects/{pid}/script', json={
    'text': test_text, 'style': 'manhua', 'panels_per_page': 4, 'max_panels': 6, 'language': 'en'
})
assert r.status_code == 200, r.text
script_data = r.json()
ch_id = script_data['chapter_id']
n_panels = len(script_data['panel_script']['panels'])
total_dlg = sum(len(p.get('dialogue', [])) for p in script_data['panel_script']['panels'])
print(f'  Project: {pid}, Chapter: {ch_id}, Panels: {n_panels}, Dialogues: {total_dlg}')

# Start Render Job
r = requests.post(f'{base}/projects/{pid}/chapters/{ch_id}/render', json={'quality': 'draft'})
assert r.status_code == 200, r.text
render_job_id = r.json()['job_id']
print(f'  Render job started: {render_job_id}')

# Poll Render Job until completed
completed = False
for i in range(20):
    r = requests.get(f'{base}/render-jobs/{render_job_id}')
    assert r.status_code == 200, r.text
    if r.json()['status'] == 'completed':
        completed = True
        break
    time.sleep(1)

assert completed, "Render job didn't complete in time"
print('  Render job completed!')


# ══════════════════════════════════════════════
# Test 1: Compose Webtoon — Real Image
# ══════════════════════════════════════════════
print('\n=== Test 1: Compose Chapter (Webtoon, JPG) ===')
r = requests.post(f'{base}/projects/{pid}/chapters/{ch_id}/compose', json={
    'render_job_id': render_job_id,
    'layout': 'webtoon',
    'language': 'en',
    'add_bubbles': True,
    'add_sfx': True,
    'export_format': 'jpg'
})
assert r.status_code == 200, r.text
compose_job = r.json()
c_job_id = compose_job['job_id']
print(f'  Compose job: {c_job_id}')

assert compose_job['status'] == 'completed'
assert len(compose_job['pages']) >= 1, "Should have at least 1 page"

for page in compose_job['pages']:
    assert page['width'] > 0
    assert page['height'] > 0
    assert '/mock/' not in page['image_url'], "Should NOT be mock URL"
    assert page['image_url'].endswith('.jpg'), f"Should be .jpg, got: {page['image_url']}"
    
    # Verify file is servable via HTTP
    img_r = requests.get(f"{output_base}{page['image_url']}")
    assert img_r.status_code == 200, f"Image not accessible at {page['image_url']}: {img_r.status_code}"
    assert len(img_r.content) > 1000, "Image file seems too small"
    print(f'  Page {page["page_number"]}: {page["width"]}x{page["height"]} — {len(img_r.content):,} bytes — {page["image_url"]}')

# Check bubble count matches total dialogue
assert len(compose_job['bubble_placements']) == min(total_dlg, n_panels * 2), \
    f"Bubble count {len(compose_job['bubble_placements'])} vs expected (max 2/panel)"
print(f'  Bubbles: {len(compose_job["bubble_placements"])}')


# ══════════════════════════════════════════════
# Test 2: Compose manga_4panel — No bubbles, PNG
# ══════════════════════════════════════════════
print('\n=== Test 2: Compose (manga_4panel, PNG, no bubbles) ===')
r = requests.post(f'{base}/projects/{pid}/chapters/{ch_id}/compose', json={
    'render_job_id': render_job_id,
    'layout': 'manga_4panel',
    'add_bubbles': False,
    'add_sfx': False,
    'export_format': 'png'
})
assert r.status_code == 200, r.text
c2 = r.json()
expected_pages = (n_panels + 3) // 4
assert len(c2['pages']) == expected_pages, f"Expected {expected_pages} pages, got {len(c2['pages'])}"
assert len(c2['bubble_placements']) == 0, "No bubbles when add_bubbles=False"

for page in c2['pages']:
    assert page['image_url'].endswith('.png')
    img_r = requests.get(f"{output_base}{page['image_url']}")
    assert img_r.status_code == 200
    print(f'  Page {page["page_number"]}: {page["width"]}x{page["height"]} — {len(img_r.content):,} bytes')

print(f'  manga_4panel OK: {len(c2["pages"])} pages, 0 bubbles')


# ══════════════════════════════════════════════
# Test 3: Compose manga_2col — WebP
# ══════════════════════════════════════════════
print('\n=== Test 3: Compose (manga_2col, WebP) ===')
r = requests.post(f'{base}/projects/{pid}/chapters/{ch_id}/compose', json={
    'render_job_id': render_job_id,
    'layout': 'manga_2col',
    'add_bubbles': True,
    'export_format': 'webp'
})
assert r.status_code == 200, r.text
c3 = r.json()
expected_pages_2col = (n_panels + 5) // 6
assert len(c3['pages']) == expected_pages_2col, f"Expected {expected_pages_2col} pages, got {len(c3['pages'])}"
for page in c3['pages']:
    assert page['image_url'].endswith('.webp')
    img_r = requests.get(f"{output_base}{page['image_url']}")
    assert img_r.status_code == 200
    print(f'  Page {page["page_number"]}: {page["width"]}x{page["height"]} — {len(img_r.content):,} bytes')

print(f'  manga_2col OK: {len(c3["pages"])} pages')


# ══════════════════════════════════════════════
# Test 4: Error Handling
# ══════════════════════════════════════════════
print('\n=== Test 4: Error Handling ===')

r = requests.post(f'{base}/projects/{pid}/chapters/{ch_id}/compose', json={
    'render_job_id': 'invalid_job_id',
})
assert r.status_code == 400
print('  Invalid render job rejected')

r = requests.post(f'{base}/projects/{pid}/chapters/wrong_chapter/compose', json={
    'render_job_id': render_job_id,
})
assert r.status_code in [400, 404]
print('  Invalid chapter rejected')

r = requests.post(f'{base}/projects/wrong_project/chapters/{ch_id}/compose', json={
    'render_job_id': render_job_id,
})
assert r.status_code in [400, 404]
print('  Cross-project render job rejected')

# Compose with uncompleted render job
r = requests.post(f'{base}/projects/{pid}/chapters/{ch_id}/render', json={'quality': 'draft'})
dummy_job_id = r.json()['job_id']
r = requests.post(f'{base}/projects/{pid}/chapters/{ch_id}/compose', json={
    'render_job_id': dummy_job_id,
})
assert r.status_code == 400
print('  Uncompleted render job rejected')


# ══════════════════════════════════════════════
# Test 5: Regenerate Compose Job
# ══════════════════════════════════════════════
print('\n=== Test 5: Regenerate Compose Job ===')
r = requests.post(f'{base}/compose-jobs/{c_job_id}/regenerate')
assert r.status_code == 200, r.text
regen = r.json()
assert regen['status'] == 'completed'
assert '_v2' in regen['pages'][0]['image_url'], "Should have v2 in URL"
img_r = requests.get(f"{output_base}{regen['pages'][0]['image_url']}")
assert img_r.status_code == 200
print(f'  Regenerated: {regen["pages"][0]["image_url"]} — {len(img_r.content):,} bytes')


# ══════════════════════════════════════════════
# Summary
# ══════════════════════════════════════════════
print('\n' + '=' * 55)
print('  ALL PHASE 5B (PILLOW) TESTS PASSED!')
print('=' * 55)
print(f'\nOutput URLs (open in browser):')
for page in compose_job['pages']:
    print(f'  {output_base}{page["image_url"]}')
