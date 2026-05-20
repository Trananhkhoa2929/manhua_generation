# Setup Anthropic API Key

## Step 1: Get API Key

1. Go to [console.anthropic.com](https://console.anthropic.com)
2. Sign in or create account
3. Navigate to **API Keys** section
4. Click **Create Key**
5. Copy the key (starts with `sk-ant-`)

## Step 2: Add to .env

Open `d:\Create_Image\.env` and add:

```env
GEMINI_API_KEY=AIzaSyD_tzSVIKpeU-zV7pvl3uG6jbzu9OP5X9U
NVIDIA_API_KEY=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
ANTHROPIC_API_KEY=sk-ant-xxxxxxxxxxxxxxxxxxxxx
```

Replace `sk-ant-xxxxxxxxxxxxxxxxxxxxx` with your actual key.

## Step 3: Verify

```bash
cd d:\Create_Image
python -c "from dotenv import load_dotenv; load_dotenv(); import os; print('✓ ANTHROPIC_API_KEY loaded' if os.getenv('ANTHROPIC_API_KEY') else '❌ Missing')"
```

---

## Why Anthropic?

- **Claude 3.5 Sonnet:** Best-in-class understanding of nuanced text structure
- **Prefix Caching:** 10x cheaper after first chapter (system prompts are static)
- **Structured Output:** Excellent JSON generation reliability
- **Vietnam Support:** Strong Vietnamese language understanding

## Cost Estimate

| Scenario | Cost |
|---|---|
| Single chapter (3000–5000 words) | ~$0.06 |
| 10 chapters (with cache) | ~$0.11 (91% savings) |
| 100 chapters (with cache) | ~$0.61 (85% savings) |

---

Once you have the API key, run:

```bash
cd d:\Create_Image\output\co_chan_nhan\chuong_1
python run_chapter_segmentation.py --step 1
```
