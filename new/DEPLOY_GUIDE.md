# Deploy Guide — 3-Step Pipeline

Pipeline moi chi con 3 worker va 3 endpoint:

1. `pipeline-qwen`
Qwen toi uu prompt cho tung luot sinh anh.

2. `pipeline-zimage-turbo`
Xu ly luot anh dau tien.
- Luong text-to-image: `prompt -> qwen -> zimage-turbo txt2img`
- Luong co reference: `prompt + reference -> qwen -> zimage-turbo img2img`

3. `pipeline-zimage`
Xu ly luot cuoi cho texture, skin, anh sang va polish.

## Kien truc

```
Frontend -> FastAPI -> RunPod endpoints
                     |- qwen-endpoint
                     |- zimage-turbo-endpoint
                     `- zimage-endpoint
```

## Docker images

Build trong `new/workers`:

1. `your-user/pipeline-qwen:latest`
2. `your-user/pipeline-zimage-turbo:latest`
3. `your-user/pipeline-zimage:latest`

## Model can tai

Tai vao network volume bang `new/workers/download_models.sh`:

1. `Qwen/Qwen2.5-7B-Instruct`
2. `Tongyi-MAI/Z-Image-Turbo`
3. `Tongyi-MAI/Z-Image`

Khong con can:

- `Qwen-Image-Edit-2511`
- `Qwen-Image-2512`
- `AnyPose`
- `Qwen-Image-2512-Lightning`

## Env cho API

```
RUNPOD_API_KEY=your_runpod_api_key
ZIMAGE_TURBO_ENDPOINT_ID=your_zimage_turbo_endpoint_id
ZIMAGE_ENDPOINT_ID=your_zimage_endpoint_id
QWEN_ENDPOINT_ID=your_qwen_endpoint_id
FRONTEND_URLS=http://localhost:3001
```

## Luong xu ly

### 1. Text to image

`prompt -> enhance -> generate -> refine`

- `enhance`: Qwen viet lai prompt
- `generate`: Z-Image Turbo txt2img
- `refine`: Z-Image img2img final pass

### 2. Prompt + reference image

`prompt + reference -> enhance -> generate -> refine`

- `enhance`: Qwen viet lai prompt
- `generate`: Z-Image Turbo img2img tu reference image
- `refine`: Z-Image img2img final pass

## Ghi chu van hanh

- `generate` la step bat buoc.
- `refine` co the tat neu muon lay ket qua nhanh hon.
- `enhance` co the tat neu muon truyen prompt thang vao model.

## Cach chay he thong

1. **Khoi dong Backend**:
   ```powershell
   d:\Create_Image\new\api\venv\Scripts\python.exe -m uvicorn new.api.main:app --port 8001 --reload
   ```

2. **Khoi dong Frontend**:
   ```powershell
   cd d:\Create_Image\new\web
   npm run dev -- -p 3001
   ```

3. **Truy cap**: `http://localhost:3001`
