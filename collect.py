
import json
import os
import time
import urllib.request
import urllib.parse
from datetime import datetime, timezone

TAG = "戦術対抗戦"
API_BASE = "https://note.com/api/v3/hashtags/"
PER_PAGE = 50

# 初回の全件収集で最大何ページまで遡るか
# 200ページ = 最大10,000件相当
MAX_PAGES = 200

DATA_FILE = "articles.json"
META_FILE = "metadata.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}


def load_json(filename, default):
    if not os.path.exists(filename):
        return default

    try:
        with open(filename, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(filename, data):
    temp_file = filename + ".tmp"

    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    os.replace(temp_file, filename)


def fetch_page(page):
    encoded_tag = urllib.parse.quote(TAG, safe="")
    url = (
        API_BASE + encoded_tag +
        "/notes?order=new&page=" + str(page)
    )

    request = urllib.request.Request(url, headers=HEADERS)

    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))

    data = result.get("data", result)

    notes = data.get("notes", [])

    if not isinstance(notes, list):
        raise ValueError("APIから記事一覧を取得できませんでした")

    return notes, data


def get_article_url(note):
    # APIの形式に応じてURLを取得
    direct_url = note.get("noteUrl") or note.get("url")

    if isinstance(direct_url, str) and direct_url.startswith(
        "https://note.com/"
    ):
        return direct_url

    key = note.get("key")
    user = note.get("user") or {}

    user_id = (
        user.get("urlname")
        or note.get("user_id")
        or note.get("username")
    )

    if key and user_id:
        return f"https://note.com/{user_id}/n/{key}"

    return None


def get_article(note):
    url = get_article_url(note)

    if not url:
        return None

    return {
        "url": url,
        "title": note.get("name") or note.get("title") or "",
        "collected_at": datetime.now(timezone.utc).isoformat(),
    }


def main():
    existing = load_json(DATA_FILE, [])

    if not isinstance(existing, list):
        raise ValueError("既存記事データの形式が不正です")

    existing_urls = {
        article.get("url")
        for article in existing
        if isinstance(article, dict) and article.get("url")
    }

    # 初回は全ページを収集
    # 2回目以降は新着記事を取得し、既存記事が見つかったら終了
    initial_run = len(existing_urls) == 0

    collected = []
    seen_urls = set(existing_urls)

    pages_fetched = 0

    for page in range(1, MAX_PAGES + 1):
        notes, page_data = fetch_page(page)
        pages_fetched += 1

        if not notes:
            break

        found_existing = False

        for note in notes:
            article = get_article(note)

            if not article:
                continue

            url = article["url"]

            if url in seen_urls:
                found_existing = True
                continue

            seen_urls.add(url)
            collected.append(article)

        # 初回は最後のページまで収集する
        # 2回目以降は既存記事に到達した時点で停止する
        if not initial_run and found_existing:
            break

        # APIが最後のページを示している場合は停止
        is_last_page = page_data.get("is_last_page")

        if is_last_page is True:
            break

        # 50件未満なら最後のページと判断
        if len(notes) < PER_PAGE:
            break

        time.sleep(1)

    # 取得した新規記事を既存記事に追加
    merged = existing + collected

    # URL重複を再確認
    unique = []
    unique_urls = set()

    for article in merged:
        url = article.get("url")

        if not url or url in unique_urls:
            continue

        unique_urls.add(url)
        unique.append(article)

    # 新規記事が取得できた場合、または初回収集の場合に保存
    if collected or initial_run:
        save_json(DATA_FILE, unique)

    metadata = {
        "last_updated": datetime.now(timezone.utc).isoformat(),
        "total_articles": len(unique),
        "new_articles": len(collected),
        "pages_fetched": pages_fetched,
        "initial_collection": initial_run,
        "max_pages": MAX_PAGES,
    }

    save_json(META_FILE, metadata)

    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
