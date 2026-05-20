"""Test script for Phase 2: Character Bible & Style Lock"""
import requests
import json
import base64
from io import BytesIO

base = 'http://localhost:8001/v1/manga'


def create_test_image_b64(color=(255, 0, 0), size=(256, 256)):
    """Create a small test image as base64."""
    try:
        from PIL import Image
        img = Image.new('RGB', size, color)
        buf = BytesIO()
        img.save(buf, format='PNG')
        return base64.b64encode(buf.getvalue()).decode()
    except ImportError:
        # Fallback: return a minimal valid PNG
        import struct, zlib
        w, h = size
        raw = b''
        for _ in range(h):
            raw += b'\x00' + bytes(color) * w
        png = b'\x89PNG\r\n\x1a\n'
        ihdr = struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)
        png += _chunk(b'IHDR', ihdr)
        png += _chunk(b'IDAT', zlib.compress(raw))
        png += _chunk(b'IEND', b'')
        return base64.b64encode(png).decode()


def _chunk(ct, data):
    import struct, zlib
    c = ct + data
    return struct.pack('>I', len(data)) + c + struct.pack('>I', zlib.crc32(c) & 0xFFFFFFFF)


# ══════════════════════════════════════════════
# Test 1: Create project + character
# ══════════════════════════════════════════════
print('=== Test 1: Create project ===')
r = requests.post(f'{base}/projects', json={
    'title': 'Phase 2 Test',
    'style': 'manhua',
})
assert r.status_code == 200
pid = r.json()['id']
print(f'  Project: {pid}')

print('=== Adding characters ===')
r = requests.post(f'{base}/projects/{pid}/characters', json={
    'project_id': pid,
    'name': 'Minh',
    'description': 'Young man, 20yo, short black hair, brown eyes, white shirt',
})
assert r.status_code == 200
char_minh = r.json()
print(f'  Minh: id={char_minh["id"]}, trigger={char_minh["trigger_word"]}')

r = requests.post(f'{base}/projects/{pid}/characters', json={
    'project_id': pid,
    'name': 'Linh',
    'description': 'Young woman, 19yo, long black hair, blue eyes, elegant dress',
})
assert r.status_code == 200
char_linh = r.json()
print(f'  Linh: id={char_linh["id"]}, trigger={char_linh["trigger_word"]}')


# ══════════════════════════════════════════════
# Test 2: Upload reference images
# ══════════════════════════════════════════════
print('\n=== Test 2: Upload reference images ===')
test_images = [create_test_image_b64((200, 100, 50)) for _ in range(5)]

r = requests.post(
    f'{base}/projects/{pid}/characters/{char_minh["id"]}/references',
    json={'images_b64': test_images}
)
assert r.status_code == 200
ref_result = r.json()
print(f'  Minh refs: {ref_result["images_saved"]} saved')


# ══════════════════════════════════════════════
# Test 3: Start LoRA training
# ══════════════════════════════════════════════
print('\n=== Test 3: Start LoRA training ===')
r = requests.post(
    f'{base}/projects/{pid}/characters/{char_minh["id"]}/train',
    json={}
)
assert r.status_code == 200
train_result = r.json()
status = train_result['status']
job_id = train_result['job_id']
print(f'  Job: {job_id}')
print(f'  Status: {status}')
print(f'  LoRA path: {train_result.get("lora_output_path", "N/A")}')

# Verify character is now "ready"
r = requests.get(f'{base}/projects/{pid}/characters')
assert r.status_code == 200
chars = r.json()
minh_updated = [c for c in chars if c['id'] == char_minh['id']][0]
print(f'  Minh LoRA status: {minh_updated["lora_status"]}')


# ══════════════════════════════════════════════
# Test 4: List training jobs
# ══════════════════════════════════════════════
print('\n=== Test 4: Training jobs ===')
r = requests.get(f'{base}/projects/{pid}/training-jobs')
assert r.status_code == 200
jobs = r.json()
print(f'  Jobs count: {len(jobs)}')

r = requests.get(f'{base}/training-jobs/{job_id}')
assert r.status_code == 200
print(f'  Job detail: status={r.json()["status"]}')


# ══════════════════════════════════════════════
# Test 5: Style presets
# ══════════════════════════════════════════════
print('\n=== Test 5: Style presets ===')
r = requests.get(f'{base}/styles')
assert r.status_code == 200
styles = r.json()
print(f'  Available styles: {len(styles)}')
for s in styles:
    name = s['name']
    trigger = s['trigger_word']
    print(f'    - {name} (trigger: {trigger})')

# Filter by style
r = requests.get(f'{base}/styles?style=manhua')
assert r.status_code == 200
print(f'  Manhua styles: {len(r.json())}')


# ══════════════════════════════════════════════
# Test 6: Consistency preview
# ══════════════════════════════════════════════
print('\n=== Test 6: Consistency preview ===')
r = requests.post(
    f'{base}/projects/{pid}/characters/{char_minh["id"]}/preview',
    json={'test_prompt': 'young man standing in a cafe, looking out the window, rainy evening'}
)
assert r.status_code == 200
preview = r.json()
print(f'  Original: {preview["original_prompt"][:60]}...')
print(f'  Injected: {preview["injected_prompt"][:80]}...')
print(f'  LoRA config: {preview["lora_config"]}')
print(f'  Has IP-Adapter ref: {preview["has_ip_adapter_ref"]}')
print(f'  Style trigger: {preview["style_trigger"]}')


# ══════════════════════════════════════════════
# Test 7: Build panel config
# ══════════════════════════════════════════════
print('\n=== Test 7: Panel generation config ===')
r = requests.post(
    f'{base}/projects/{pid}/panels/1/build-config',
    json={
        'prompt': 'two people sitting in cafe, warm lighting, manhua style',
        'characters_in_frame': [
            {'id': char_minh['id'], 'action': 'sitting', 'expression': 'pensive', 'position': 'left'},
            {'id': char_linh['id'], 'action': 'smiling', 'expression': 'gentle', 'position': 'right'},
        ]
    }
)
assert r.status_code == 200
config = r.json()
gen_config = config['generation_config']
print(f'  Panel ID: {config["panel_id"]}')
print(f'  Prompt: {gen_config["prompt"][:80]}...')
print(f'  LoRA config: {gen_config["lora_config"]}')
print(f'  IP-Adapter images: {len(gen_config["ip_adapter_images"])}')
print(f'  Style preset: {gen_config["style_preset_id"]}')


print('\n' + '=' * 50)
print('ALL PHASE 2 TESTS PASSED!')
print('=' * 50)
