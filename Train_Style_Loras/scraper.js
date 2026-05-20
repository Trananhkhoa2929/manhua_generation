import * as cheerio from 'cheerio';
import fs from 'fs-extra';
import path from 'path';
import sharp from 'sharp';

const USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36';
let luotTruyenCookieCache;

function isLuotTruyenUrl(rawUrl) {
    try {
        return /luottruyen/i.test(new URL(rawUrl).hostname);
    } catch {
        return /luottruyen/i.test(rawUrl || '');
    }
}

function getLuotTruyenCookie() {
    if (luotTruyenCookieCache !== undefined) {
        return luotTruyenCookieCache;
    }

    const fromEnv = (process.env.LUOTTRUYEN_COOKIE || '').trim();
    if (fromEnv) {
        luotTruyenCookieCache = fromEnv;
        return luotTruyenCookieCache;
    }

    const cookieFile = path.join(process.cwd(), '.luottruyen-cookies');
    if (fs.existsSync(cookieFile)) {
        luotTruyenCookieCache = fs.readFileSync(cookieFile, 'utf8').trim();
        return luotTruyenCookieCache;
    }

    luotTruyenCookieCache = '';
    return luotTruyenCookieCache;
}

function parseChapterNumber(title = '', href = '') {
    const match = title.match(/(?:chương|chuong|chap|chapter)\s*(\d+(?:\.\d+)?)/i)
        || href.match(/chapter-(\d+(?:\.\d+)?)/i)
        || title.match(/(\d+(?:\.\d+)?)/);
    return match ? Number(match[1]) : -1;
}

async function fetchLuotTruyenChapters(storyUrl, storyId) {
    const origin = new URL(storyUrl).origin;
    const cookie = getLuotTruyenCookie();
    const response = await fetchWithRetry(`${origin}/Story/ListChapterByStoryID`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'X-Requested-With': 'XMLHttpRequest',
            'Referer': storyUrl,
            ...(cookie ? { 'Cookie': cookie } : {})
        },
        body: `StoryID=${encodeURIComponent(storyId)}`
    });

    const html = await response.text();
    const $ = cheerio.load(html);
    const chapters = [];
    const seen = new Set();

    $('nav ul li.row, ul li.row, li.row').each((_, li) => {
        if ($(li).hasClass('heading')) {
            return;
        }

        const $a = $(li).find('.chapter a, div.col-xs-5 a, a').first();
        const href = $a.attr('href') || '';
        const text = $a.text().trim();
        if (!href || !text) {
            return;
        }

        const absoluteUrl = href.startsWith('http') ? href : new URL(href, origin).href;
        const key = `${text}|${absoluteUrl}`;
        if (seen.has(key)) {
            return;
        }

        seen.add(key);
        chapters.push({ title: text, url: absoluteUrl, number: parseChapterNumber(text, href) });
    });

    chapters.sort((a, b) => {
        if (a.number >= 0 && b.number >= 0) {
            return a.number - b.number;
        }
        return a.title.localeCompare(b.title, 'vi');
    });

    return chapters.map(({ title, url }) => ({ title, url }));
}

async function fetchWithRetry(url, options = {}, retries = 3) {
    for (let i = 0; i < retries; i++) {
        try {
            const luotTruyen = isLuotTruyenUrl(url);
            const cookie = luotTruyen ? getLuotTruyenCookie() : '';
            const origin = new URL(url).origin;
            const response = await fetch(url, {
                headers: {
                    'User-Agent': USER_AGENT,
                    ...(luotTruyen ? {
                        'Accept-Language': 'vi-VN,vi;q=0.9,en;q=0.8',
                        'Referer': origin + '/',
                        ...(cookie ? { 'Cookie': cookie } : {})
                    } : {}),
                    ...options.headers
                },
                ...options
            });
            if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
            return response;
        } catch (e) {
            if (i === retries - 1) throw e;
            console.log(`Retry ${i + 1}/${retries} for ${url}`);
            await new Promise(resolve => setTimeout(resolve, 1000));
        }
    }
}

export async function getMangaDetail(url) {
    const response = await fetchWithRetry(url);
    const html = await response.text();
    const $ = cheerio.load(html);

    const title = $('h1').first().text().trim();
    const chapters = [];

    $('.list-chapter li, .works-chapter-item, .list_chapter li').each((_, li) => {
        const $a = $(li).find('a').first();
        const href = $a.attr('href') || '';
        const text = $a.text().trim();
        if (href) {
            const absoluteUrl = href.startsWith('http') ? href : new URL(href, url).href;
            chapters.push({ title: text, url: absoluteUrl });
        }
    });

    if (chapters.length === 0 && isLuotTruyenUrl(url)) {
        const storyId = ($('#storyID').val() || '').toString().trim() || (url.match(/-(\d+)\/?$/)?.[1] || '');
        if (storyId) {
            const luotChapters = await fetchLuotTruyenChapters(url, storyId);
            chapters.push(...luotChapters);
        }
    }

    const normalizedChapters = isLuotTruyenUrl(url) ? chapters : chapters.reverse();
    return { title, chapters: normalizedChapters };
}

export async function getChapterImages(chapterUrl) {
    const response = await fetchWithRetry(chapterUrl);
    const html = await response.text();
    const $ = cheerio.load(html);
    const images = [];

    $('.chapter_content img, #chapter-content img, .chapter_img img, .page-chapter img, #content_chap img, .reading-detail img').each((_, img) => {
        const src = $(img).attr('data-original')
            || $(img).attr('data-cdn')
            || $(img).attr('data-src')
            || $(img).attr('src') || '';
        
        if (src && !src.includes('logo') && !src.includes('banner') && !src.includes('icon')) {
            const absoluteUrl = src.startsWith('http') ? src : new URL(src, chapterUrl).href;
            images.push(absoluteUrl);
        }
    });

    return images;
}

export async function downloadImage(url, filePath, referer) {
    const response = await fetchWithRetry(url, {
        headers: {
            'Referer': referer,
            'Accept': 'image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8'
        }
    });
    const arrayBuffer = await response.arrayBuffer();
    const buffer = Buffer.from(arrayBuffer);

    const metadata = await sharp(buffer, { failOn: 'none' }).metadata();
    await fs.writeFile(filePath, buffer);
    return { skipped: false, width: metadata.width || 0, height: metadata.height || 0 };
}
