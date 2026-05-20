import { getMangaDetail, getChapterImages, downloadImage } from './scraper.js';
import fs from 'fs-extra';
import path from 'path';
import { fileURLToPath } from 'url';
import sharp from 'sharp';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function getUrlSlug(rawUrl) {
    try {
        const url = new URL(rawUrl);
        const parts = url.pathname.split('/').filter(Boolean);
        const lastPart = parts[parts.length - 1] || '';
        return lastPart.replace(/-\d+$/, '').trim() || 'manga';
    } catch {
        return 'manga';
    }
}

async function halveImageResolution(filePath) {
    const image = sharp(filePath, { failOn: 'none' });
    const metadata = await image.metadata();
    if (!metadata.width || !metadata.height) {
        return;
    }

    const newWidth = Math.max(1, Math.floor(metadata.width / 2));
    const newHeight = Math.max(1, Math.floor(metadata.height / 2));

    const outputBuffer = await image
        .resize(newWidth, newHeight, { fit: 'fill' })
        .toBuffer();

    await fs.writeFile(filePath, outputBuffer);
}

async function maybeScaleImage(filePath, width, height) {
    const sourceWidth = Number(width) || 0;
    const sourceHeight = Number(height) || 0;
    if (sourceWidth > 1000 || sourceHeight > 1000) {
        const image = sharp(filePath, { failOn: 'none' });
        const outputBuffer = await image
            .resize({
                width: 1000,
                height: 1000,
                fit: 'inside',
                withoutEnlargement: true
            })
            .toBuffer();

        await fs.writeFile(filePath, outputBuffer);
        return true;
    }

    return false;
}

async function main() {
    const url = process.argv[2];
    const maxChapters = parseInt(process.argv[3]) || 5; // Default 5 chapters

    if (!url) {
        console.error('Usage: node index.js <manga_url> [max_chapters]');
        process.exit(1);
    }

    try {
        console.log(`🔍 Fetching manga details from: ${url}`);
        const manga = await getMangaDetail(url);
        console.log(`📚 Found manga: ${manga.title}`);
        console.log(`📖 Total chapters: ${manga.chapters.length}`);
        console.log(`🧩 Auto downscale: images with width or height > 1000 will be resized to fit within 1000px`);

        const slug = getUrlSlug(url);
        const outputDir = path.join(__dirname, 'datasets', slug);
        await fs.ensureDir(outputDir);

        const chaptersToDownload = manga.chapters.slice(0, maxChapters);
        console.log(`📥 Downloading ${chaptersToDownload.length} chapters to: ${outputDir}`);
        console.log(`🚀 Processing 3 chapters at a time...`);

        let totalDownloaded = 0;
        let totalScaled = 0;
        
        // Process chapters in batches of 3
        for (let i = 0; i < chaptersToDownload.length; i += 3) {
            const batch = chaptersToDownload.slice(i, i + 3);
            const batchIndices = batch.map((_, idx) => i + idx + 1);
            
            console.log(`\n📦 Batch [${batchIndices.join(', ')} / ${chaptersToDownload.length}] starting...`);
            
            await Promise.all(batch.map(async (chapter, batchIdx) => {
                const globalIndex = i + batchIdx;
                try {
                    const chapterImages = await getChapterImages(chapter.url);
                    // Always keep only middle pages: drop exactly 2 first and 2 last.
                    const images = chapterImages.slice(2, -2);

                    await Promise.all(images.map(async (imgUrl, imgIndex) => {
                        try {
                            const urlObj = new URL(imgUrl);
                            const ext = path.extname(urlObj.pathname) || '.jpg';
                            const fileName = `${slug}_ch${globalIndex}_${imgIndex}${ext}`;
                            const filePath = path.join(outputDir, fileName);
                            const result = await downloadImage(imgUrl, filePath, chapter.url);
                            const wasScaled = await maybeScaleImage(filePath, result?.width, result?.height);
                            if (wasScaled) {
                                totalScaled++;
                            }
                            totalDownloaded++;
                        } catch (err) {
                            // Silent fail for individual images
                        }
                    }));
                    
                    console.log(`  ✅ Chapter ${globalIndex + 1} complete.`);
                } catch (err) {
                    console.error(`  ❌ Error chapter ${globalIndex + 1}: ${err.message}`);
                }
            }));
        }

        console.log(`\n✨ DONE! Total images downloaded: ${totalDownloaded}`);
        console.log(`🖼️  Total images auto-scaled: ${totalScaled}`);
        console.log(`📁 Raw path: ${outputDir}`);

    } catch (err) {
        console.error(`💥 Fatal error: ${err.message}`);
    }
}

main();
