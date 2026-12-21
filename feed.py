"""Build a self-hosted feed from public LinkedIn posts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html import escape, unescape
import json
from pathlib import Path
import re
from shutil import copyfile
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'dist'
DB = ROOT / 'archive.json'
NAMES = {'haehn':'Daniel Haehn', 'mpsych':'Machine Psychology @ UMass Boston'}


def migrate(posts):
    with urlopen('https://www.juicer.io/api/feeds/haehn', timeout=30) as response:
        for p in json.load(response)['posts']['items']:
            uid = str(p['linkedin_external_id'])
            source = p['poster_url'].strip('/').split('/')[-1]
            body = re.sub(r'<br\s*/?>', '\n', p['unformatted_message'] or '')
            posts.setdefault(uid, dict(source=source, text=unescape(re.sub('<[^>]+>', '', body)),
                date=p['external_created_at'], likes=p['like_count'], comments=p['comment_count'],
                avatar=p['poster_image'], image=p['image'], multiple=bool(p['additional_photos'])))


def add(posts, source, url, body, image=None):
    match = re.search(r'activity[:-](\d{18,20})', url)
    if not match or source not in NAMES:
        raise ValueError('Use haehn or mpsych and a LinkedIn activity URL')
    uid = match[1]
    date = datetime.fromtimestamp((int(uid) >> 22)/1000, timezone.utc)
    posts[uid] = dict(source=source, date=date.isoformat(), text=body.strip(), image=image)
    return uid


def refresh(posts):
    from selenium import webdriver
    from selenium.webdriver.support.ui import WebDriverWait
    import os
    import time
    # Ubuntu's Snap driver cannot launch the separately installed Google Chrome.
    if Path('/snap/bin/chromium.chromedriver').exists() and Path('/usr/bin/google-chrome').exists():
        os.environ.setdefault('SE_SKIP_DRIVER_IN_PATH', 'true')
    options = webdriver.ChromeOptions()
    if os.environ.get('NEWS_HEADLESS') == '1':
        options.add_argument('--headless=new')
    options.add_argument('--user-data-dir=' + str(ROOT/'.feed-chrome'))
    with webdriver.Chrome(options=options) as browser:
        for source, path in [('haehn','in/haehn/recent-activity/all/'),
                             ('mpsych','company/100647235/admin/page-posts/published/')]:
            print('Sign in if prompted. Waiting for', source)
            browser.get('https://www.linkedin.com/'+path)
            def read(driver):
                return driver.execute_script("""
                const actor = arguments[0], rows = [];
                for(const card of document.querySelectorAll('main [data-urn^="urn:li:activity:"],main [data-id^="urn:li:activity:"]')){
                  const author = card.querySelector('a[class*="actor"][href*="/in/"],a[class*="actor"][href*="/company/"]');
                  const body = card.querySelector('.update-components-text,.feed-shared-update-v2__description');
                  if(!author || !author.pathname.split('/').includes(actor) || !body) continue;
                  const image = card.querySelector('.update-components-image img, .feed-shared-image img, video');
                  rows.push([card.dataset.urn || card.dataset.id, body.innerText, image?.poster || image?.src || null]);
                }
                for(const card of document.querySelectorAll('main [componentkey^="update-card-focus"]')){
                  const author = card.querySelector('a[href*="/in/"],a[href*="/company/"]');
                  const body = card.querySelector('[data-testid="expandable-text-box"]');
                  if(!author || !author.pathname.split('/').includes(actor) || !body ||
                     /reposted this/i.test(card.innerText.slice(0,90))) continue;
                  const link = card.querySelector('a[href*="urn:li:activity:"]');
                  const urn = link?.href.match(/urn:li:activity:[0-9]+/)?.[0];
                  if(!urn) continue;
                  const image = card.querySelector('img[src*="feedshare"],img[src*="articleshare"],video[poster]');
                  rows.push([urn,body.innerText,image?.poster || image?.src || null]);
                }
                return rows;
                """, source)
            from selenium.common.exceptions import TimeoutException
            try:
                rows = WebDriverWait(browser, 25).until(read)
            except TimeoutException:
                print('No readable posts yet. Finish signing in if needed. Retrying', source, flush=True)
                if '/login' in browser.current_url or '/checkpoint' in browser.current_url or '/authwall' in browser.current_url:
                    WebDriverWait(browser, 150).until(lambda d: d.get_cookie('li_at') is not None)
                browser.get('https://www.linkedin.com/'+path)
                try:
                    rows = WebDriverWait(browser, 20).until(read)
                except TimeoutException:
                    raise SystemExit(f'Could not read posts for {source}. Nothing published. Check sign-in and page layout.')
            print('Reading recent posts for', source, flush=True)
            for _ in range(3):
                browser.execute_script('window.scrollBy(0,innerHeight*2)')
                time.sleep(2)
                rows.extend(read(browser))
            print(source, len(set(row[0] for row in rows)), 'posts found', flush=True)
            for urn, body, image in rows:
                uid = urn.split(':')[-1]
                if uid in posts and image and not (OUT / (uid + '.jpg')).exists():
                    posts[uid]['image'] = image
                if uid not in posts and body.strip():
                    add(posts, source, urn, body, image)


def download(pair):
    path, url = pair
    if path.exists() or not url:
        return
    try:
        if not re.match(r'https://(?:www\.juicer\.io|media\.licdn\.com)/',url):
            raise ValueError('unsupported host')
        if url.startswith('https://media.licdn.com/'):
            url = Request(url, headers={'User-Agent':'Mozilla/5.0', 'Referer':'https://www.linkedin.com/'})
        with urlopen(url,timeout=25) as response:
            if response.headers.get_content_type() not in ('image/jpeg','image/png','image/gif','image/webp'):
                raise ValueError('unexpected content')
            tmp = path.with_suffix('.tmp')
            tmp.write_bytes(response.read())
            tmp.replace(path)
    except Exception as error:
        print('Missing', path.name, type(error).__name__)


STYLE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LinkedIn posts</title><style>
body{margin:0;color:#383838;font:13px/1.7 system-ui;text-align:center}
article{padding:15px;overflow-wrap:anywhere}
a{color:inherit;text-decoration:none;display:block;position:relative}
a:hover b{text-decoration:underline}
.photo{display:block;width:100%;height:auto}
.avatar{display:block;position:relative;width:50px;height:50px;border:7px solid white;
border-radius:50%;margin:0 auto 14px;background:white;object-fit:cover}
.photo+.avatar{margin-top:-32px}
.photo+ b{display:block;margin-top:14px}
p{white-space:pre-line;margin:14px 0 24px}
footer{color:#777;font-size:14px}
i{position:absolute;top:7px;right:10px;color:white;text-shadow:0 1px 4px black;font:20px system-ui}
@media (max-height:550px){
  .photo{max-height:48vh;object-fit:contain}
  .avatar{margin-bottom:6px}
  p{margin:6px 0 10px}
}
</style><main>"""


def select_posts(posts, hidden):
    from PIL import Image, ImageChops, ImageStat
    def priority(uid):
        post = posts[uid]
        return post['source'] == 'mpsych', datetime.fromisoformat(post['date'])

    selected = {}
    thumbnails = []
    for uid in sorted((i for i in posts if i not in hidden), key=priority, reverse=True):
        path = OUT / (uid + '.jpg')
        if not path.exists():
            continue
        try:
            with Image.open(path) as photo:
                thumb = photo.convert('RGB').resize((32, 32))
        except OSError:
            print('Unreadable picture:', path.name)
            continue
        # Allow minor differences from JPEG compression and resizing.
        if any(sum(ImageStat.Stat(ImageChops.difference(thumb, old)).mean) < 3
               for old in thumbnails):
            continue
        thumbnails.append(thumb)
        selected[uid] = posts[uid]
    return selected


def render(posts):
    page = [STYLE]
    for uid,p in sorted(posts.items(),key=lambda item:datetime.fromisoformat(item[1]['date']),reverse=True):
        source = p['source']
        if not re.fullmatch('[0-9]{18,20}',uid) or source not in NAMES:
            raise ValueError(uid)
        page.append(f'<article><a target="_blank" rel="noopener" href="https://www.linkedin.com/feed/update/urn:li:activity:{uid}/">')
        for filename,kind in [(uid,'photo'),(source,'avatar')]:
            if (OUT/(filename+'.jpg')).exists():
                page.append(f'<img class="{kind}" loading="lazy" src="{filename}.jpg" alt="">')
        if p.get('multiple'):
            page.append('<i aria-label="More photos">❐</i>')
        text = p['text']
        more = '...<b>Read More</b>' if len(text)>100 else ''
        page.append(f'<b>{NAMES[source]} on LinkedIn</b><p>{escape(text[:100])}{more}</p>')
        if p.get('likes') is not None:
            page.append('<footer>💬 {} &nbsp; 👍 {}</footer>'.format(int(p['comments'] or 0),int(p['likes'])))
        page.append('</a></article>')
    tmp = OUT/'index.tmp'
    tmp.write_text('\n'.join(page)+'</main></html>',encoding='utf8')
    tmp.replace(OUT/'index.html')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action',nargs='?',default='build',choices=['build','migrate','add','refresh','retry','hide','show','hidden'])
    parser.add_argument('fields',nargs='*')
    parser.add_argument('--publish', action='store_true', help='Push visible feed to gh-pages')
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    posts = json.loads(DB.read_text(encoding='utf8')) if DB.exists() else {}
    visibility = ROOT / 'hidden.json'
    hidden = set(json.loads(visibility.read_text())) if visibility.exists() else set()
    if args.action == 'hidden':
        for uid in sorted(hidden, reverse=True):
            print(uid, ' '.join(posts.get(uid, {}).get('text', '').split())[:90])
        print(len(hidden), 'hidden posts')
        return
    if args.action in ('hide', 'show'):
        if not args.fields:
            parser.error('Provide a post link or activity ID')
        for field in args.fields:
            match = re.search(r'(?:^|activity[:-])([0-9]{18,20})(?![0-9])', field.strip())
            if not match or match[1] not in posts:
                parser.error('Unknown post. Copy the link from the generated feed.')
            if args.action == 'hide':
                hidden.add(match[1])
            else:
                hidden.discard(match[1])
        tmp = visibility.with_suffix('.tmp')
        tmp.write_text(json.dumps(sorted(hidden), indent=2))
        tmp.replace(visibility)
    elif args.action == 'migrate':
        migrate(posts)
    elif args.action == 'refresh':
        refresh(posts)
    elif args.action == 'add':
        if len(args.fields) not in (3,4):
            parser.error('add SOURCE URL "post text" [photo.jpg]')
        uid = add(posts,*args.fields[:3])
        if len(args.fields)==4:
            copyfile(args.fields[3],OUT/(uid+'.jpg'))
    if not posts:
        parser.error('Run migrate, refresh or add first')
    if args.action in ('migrate', 'refresh', 'add', 'retry'):
        tmp = DB.with_suffix('.tmp')
        tmp.write_text(json.dumps(posts,ensure_ascii=False,indent=2),encoding='utf8')
        tmp.replace(DB)
        jobs = {OUT/(uid+'.jpg'):p.get('image') for uid,p in posts.items()}
        for p in posts.values():
            if p.get('avatar'):
                jobs.setdefault(OUT/(p['source']+'.jpg'),p['avatar'])
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(download,jobs.items()))
    visible = select_posts(posts, hidden)
    render(visible)
    if args.publish:
        from pages import publish
        publish(OUT)
    print(len(visible),'visible posts:',(OUT/'index.html').as_uri())


if __name__ == '__main__':
    main()
