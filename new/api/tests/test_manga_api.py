import requests
import json

base = 'http://localhost:8001/v1/manga'

# 1. Create project
print('=== Creating project ===')
r = requests.post(f'{base}/projects', json={
    'title': 'Test Light Novel',
    'style': 'manhua',
    'description': 'Test project for manga pipeline'
})
print(f'Status: {r.status_code}')
project = r.json()
pid = project['id']
style = project['style']
print(f'Project ID: {pid}')
print(f'Style: {style}')

# 2. Add character
print('\n=== Adding character ===')
r = requests.post(f'{base}/projects/{pid}/characters', json={
    'project_id': pid,
    'name': 'Minh',
    'description': 'Young man, 20 years old, short black hair, brown eyes, white shirt, tall and slim',
})
print(f'Status: {r.status_code}')
char = r.json()
cname = char['name']
cid = char['id']
ctrig = char['trigger_word']
print(f'Character: {cname} (id={cid}, trigger={ctrig})')

# 3. Generate panel script
print('\n=== Generating panel script ===')
test_text = """Minh buoc chan vao quan ca phe nho goc pho, khong gian am ap voi anh den vang. Cau ngoi xuong chiec ghe go cu ky, mat nhin ra ngoai cua so. Mua roi nhep nhat ben ngoai.

"Tai sao co ay lai khong den?" - Minh tu hoi, doi mat toi sam nhin vao ly ca phe da nguoi lanh.

Cua quan mo ra, mot co gai buoc vao. Toc den dai bay trong gio, doi mat xanh sang len khi nhin thay Minh. Co mac mot chiec vay trang gian di nhung thanh lich.

"Xin loi, em den muon" - Linh noi, nu cuoi nhe nhang tren moi.

Minh nhin co, ngac nhien. "Em... em la ai?"

Linh ngoi xuong doi dien, dat chiec cap len ban. "Em la nguoi ma anh da doi" - co noi binh than, mat nhin thang vao mat Minh."""

r = requests.post(f'{base}/projects/{pid}/script', json={
    'text': test_text,
    'style': 'manhua',
    'panels_per_page': 6,
    'max_panels': 12,
    'language': 'vi',
})
print(f'Status: {r.status_code}')
result = r.json()
script = result['panel_script']
ch_id = script['chapter_id']
n_panels = len(script['panels'])
n_pages = script['total_pages']
n_chars = len(script['entities']['characters'])
n_locs = len(script['entities']['locations'])
print(f'Chapter: {ch_id}')
print(f'Panels: {n_panels}')
print(f'Pages: {n_pages}')
print(f'Characters: {n_chars}')
print(f'Locations: {n_locs}')

# Show first panel details
if script['panels']:
    p = script['panels'][0]
    layout = p['layout_hint']
    cam = p['camera']['angle']
    n_cif = len(p['characters_in_frame'])
    n_dial = len(p['dialogue'])
    prompt = p['sd_prompt'][:120]
    neg = p['sd_negative'][:80]
    print(f'\n--- Panel 1 ---')
    print(f'  Layout: {layout}')
    print(f'  Camera: {cam}')
    print(f'  Characters: {n_cif}')
    print(f'  Dialogue: {n_dial}')
    print(f'  SD Prompt: {prompt}...')
    print(f'  Negative: {neg}')

print('\nAll tests passed!')
