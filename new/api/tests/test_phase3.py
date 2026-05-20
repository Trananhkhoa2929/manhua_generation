"""Test script for Phase 3: Layout Engine & ControlNet Storyboarding"""
import requests
import json

base = 'http://localhost:8001/v1/manga'

# ══════════════════════════════════════════════
# Setup: Create project + chapter
# ══════════════════════════════════════════════
print('=== Setup: Project + Script ===')
r = requests.post(f'{base}/projects', json={'title': 'Phase 3 Test', 'style': 'manhua'})
assert r.status_code == 200
pid = r.json()['id']

test_text = """Minh buoc vao quan ca phe, ngoi xuong va nhin ra cua so. Mua roi ngoai kia.
"Tai sao co ay khong den?" - Minh tu hoi.
Cua mo ra, Linh buoc vao, toc bay trong gio. "Xin loi em den muon."
Minh ngac nhien nhin co. "Em la ai?"
Linh ngoi xuong, dat cap len ban. "Em la nguoi anh doi."
Minh dung day, nam tay co. "Di thoi." Ho buoc ra ngoai mua."""

r = requests.post(f'{base}/projects/{pid}/script', json={
    'text': test_text, 'style': 'manhua', 'panels_per_page': 6, 'max_panels': 12, 'language': 'vi'
})
assert r.status_code == 200
ch_id = r.json()['chapter_id']
n_panels = len(r.json()['panel_script']['panels'])
print(f'  Project: {pid}, Chapter: {ch_id}, Panels: {n_panels}')


# ══════════════════════════════════════════════
# Test 1: Generate storyboard
# ══════════════════════════════════════════════
print('\n=== Test 1: Generate storyboard ===')
r = requests.post(f'{base}/projects/{pid}/chapters/{ch_id}/storyboard?layout_type=webtoon')
assert r.status_code == 200
sb = r.json()
print(f'  Layout: {sb["layout_type"]}')
print(f'  Panels: {sb["total_panels"]}')
print(f'  Pages: {sb["total_pages"]}')
print(f'  ControlNet summary: {sb["controlnet_summary"]}')
print(f'  Unique locations: {sb["unique_locations"]}')

# Show first 3 panel configs
for pc in sb['panel_configs'][:3]:
    pid_num = pc['panel_id']
    dims = pc['dimensions']
    cns = [cn['type'] for cn in pc['controlnets']]
    pose = pc['pose_template']['id'] if pc['pose_template'] else 'none'
    regions = len(pc['regional_prompts'])
    print(f'  Panel {pid_num}: {dims["width"]}x{dims["height"]}px, CN={cns}, pose={pose}, regions={regions}')

# Show page layout
print(f'\n  Page layout (first 4):')
for pl in sb['page_layout'][:4]:
    p = pl['panel_id']
    x = pl['x']
    y = pl['y']
    w = pl['width']
    h = pl['height']
    layout = pl['layout_hint']
    print(f'    Panel {p}: ({x},{y}) {w}x{h} [{layout}]')


# ══════════════════════════════════════════════
# Test 2: Pose templates
# ══════════════════════════════════════════════
print('\n=== Test 2: Pose templates ===')
r = requests.get(f'{base}/poses')
assert r.status_code == 200
poses = r.json()
print(f'  Total poses: {len(poses)}')

# Filter by character count
r = requests.get(f'{base}/poses?characters=2')
assert r.status_code == 200
two_char = r.json()
print(f'  2-character poses: {len(two_char)}')
for p in two_char:
    print(f'    - {p["id"]}: {p["description"]}')

# Filter by camera
r = requests.get(f'{base}/poses?camera=close_up')
assert r.status_code == 200
closeup = r.json()
print(f'  Close-up poses: {len(closeup)}')

# Get specific pose
r = requests.get(f'{base}/poses/pose_convo_face')
assert r.status_code == 200
pose = r.json()
print(f'  Specific pose: {pose["id"]} - {pose["description"]}')


# ══════════════════════════════════════════════
# Test 3: Background cache
# ══════════════════════════════════════════════
print('\n=== Test 3: Background cache ===')

# Cache a background
r = requests.post(
    f'{base}/projects/{pid}/backgrounds/loc_01/cache',
    params={'depth_b64': 'fake_depth_data', 'canny_b64': 'fake_canny_data'}
)
assert r.status_code == 200
print(f'  Cached: {r.json()["cached"]}')

# Check cache
r = requests.get(f'{base}/projects/{pid}/backgrounds/loc_01/cache')
assert r.status_code == 200
cache = r.json()
print(f'  loc_01 has_depth={cache["has_depth"]}, has_canny={cache["has_canny"]}')

# Check non-cached location
r = requests.get(f'{base}/projects/{pid}/backgrounds/loc_99/cache')
assert r.status_code == 200
cache2 = r.json()
print(f'  loc_99 has_depth={cache2["has_depth"]}, has_canny={cache2["has_canny"]}')

# Clear cache
r = requests.delete(f'{base}/projects/{pid}/backgrounds/cache?location_id=loc_01')
assert r.status_code == 200
print(f'  Cleared: {r.json()["cleared"]}')


# ══════════════════════════════════════════════
# Test 4: Manga layout type
# ══════════════════════════════════════════════
print('\n=== Test 4: Manga 2-column layout ===')
r = requests.post(f'{base}/projects/{pid}/chapters/{ch_id}/storyboard?layout_type=manga_2col')
assert r.status_code == 200
sb2 = r.json()
print(f'  Layout: {sb2["layout_type"]}')
print(f'  Page width: {sb2["page_config"]["width"]}px')
if sb2['page_layout']:
    first = sb2['page_layout'][0]
    print(f'  First panel: ({first["x"]},{first["y"]}) {first["width"]}x{first["height"]}')


print('\n' + '=' * 50)
print('ALL PHASE 3 TESTS PASSED!')
print('=' * 50)
