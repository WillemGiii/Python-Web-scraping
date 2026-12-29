"""
LINE TODAY 電影清單與網友短評爬蟲
Crawl4AI + BeautifulSoup + Pandas
安裝：python -m pip install -U crawl4ai beautifulsoup4 pandas
瀏覽器初始化：crawl4ai-setup
執行：python Crawl4AI_Movie_Reviews.py

使用 Crawl4AI 目前文件的 CrawlerRunConfig API。
網頁的 CSS Selector、SVG 路徑及載入方式如有改版，需重新確認。
"""

import asyncio
from urllib.parse import urljoin

from bs4 import BeautifulSoup as bs
import pandas as pd
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode


URL = "https://today.line.me/tw/v2/movie/incinemas/playing"

MOVIE_SELECTOR = "div.detailRankingItem.css-er84rx"
TITLE_SELECTOR = "h2.rankingItemHeader-title.header"
SCORE_SELECTOR = "span.iconInfo-text"
CONTENT_RATING_SELECTOR = "span.css-y8as7l"
SHOWTIME_SELECTOR = "div.rankingItemAction > a.ltcp-link"

TAB_SELECTOR = "a.ltcp-link.tabLink.movie"
REVIEW_SELECTOR = "div.css-1wyj4s8"
COMMENT_SELECTOR = "span.css-12gpsi, span.css-xcrf5c"
STAR_SELECTOR = "div.ratingStar path"

FULL_STAR_PATH = 'M12 18.344l-5.81 3.609c-.147.091-.34.046-.43-.1-.043-.07-.057-.152-.04-.23l1.469-6.96-5.09-4.736c-.126-.118-.133-.316-.016-.442.052-.056.122-.091.198-.099l6.746-.68 2.684-6.513c.066-.16.249-.235.408-.17.077.032.138.094.17.17l2.684 6.514 6.746.68c.172.017.297.17.28.342-.008.075-.043.146-.099.198l-5.09 4.736 1.47 6.96c.036.169-.072.334-.24.37-.08.017-.161.002-.23-.04L12 18.343z'
HALF_STAR_PATH = 'M12.12 2.024c.076.031.137.093.169.17l2.684 6.513 6.746.68c.172.017.297.17.28.342-.008.075-.043.146-.099.198l-5.09 4.736 1.47 6.96c.036.169-.072.334-.24.37-.08.017-.161.002-.23-.04L12 18.343l-5.81 3.61c-.147.091-.34.046-.43-.1-.043-.07-.057-.152-.04-.23l1.469-6.96-5.09-4.736c-.126-.118-.133-.316-.016-.442.052-.056.122-.091.198-.099l6.746-.68 2.684-6.513c.066-.16.249-.235.408-.17zM12 6.463v9.651l3.662 2.275-.925-4.383 3.316-3.086-4.398-.443L12 6.463z'


def get_text(parent, selector, default=None):
    """擷取指定元素的文字；元素不存在或沒有文字時，回傳預設值。"""
    node = parent.select_one(selector)
    if node is None:
        return default
    return node.get_text(" ", strip=True) or default


def parse_movie_list(html, base_url):
    """從瀏覽器渲染後的 HTML 擷取電影清單。"""
    soup = bs(html, "html.parser")
    movie_list = []

    for i, element in enumerate(soup.select(MOVIE_SELECTOR), start=1):
        title = get_text(element, TITLE_SELECTOR)
        score = get_text(element, SCORE_SELECTOR, "無評分資訊")
        content_rating = get_text(
            element, CONTENT_RATING_SELECTOR, "無分級資訊"
        )

        showtime_element = element.select_one(SHOWTIME_SELECTOR)
        href = showtime_element.get("href") if showtime_element else None

        # 標題或場次連結缺失時，無法進入下一階段，直接跳過該筆。
        if not title or not href:
            print(f"第 {i} 筆電影資訊不完整，跳過此筆資料")
            continue

        showtime_url = urljoin(base_url, href)
        movie_list.append({
            "title": title,
            "Score": score,
            "Content Rating": content_rating,
            "showtime_url": showtime_url,
        })

        print(
            f"{i}, {title}, 評分:{score}, 分級:{content_rating}, "
            f"場次連結: {showtime_url}"
        )

    return movie_list


def parse_reviews(html, movie_name):
    """保留原本透過 SVG path 的 d 屬性辨識完整星星和半顆星星的方式。"""
    soup = bs(html, "html.parser")
    reviews = []

    for comment_node in soup.select(REVIEW_SELECTOR):
        comment_text = get_text(comment_node, COMMENT_SELECTOR)
        if not comment_text:
            print(f"電影 {movie_name} 的某則評論內容不完整，跳過")
            continue

        # 使用 raw HTML 解析 SVG，而非 Markdown 或 cleaned_html。
        paths = comment_node.select(STAR_SELECTOR)
        star = 0.0
        recognized = False

        for path in paths:
            path_data = path.get("d", "")
            if path_data == FULL_STAR_PATH:
                star += 1
                recognized = True
            elif path_data == HALF_STAR_PATH:
                star += 0.5
                recognized = True

        # 找不到已知星形時，不把未知評分當作 0 分。
        if not recognized:
            star = None

        reviews.append({
            "電影名稱": movie_name,
            "評分": star,
            "評論": " ".join(comment_text.split()),
        })

    return reviews


async def main():
    # headless=False：顯示瀏覽器，適合上課觀察。
    # 改成 headless=True：在背景執行。
    browser_config = BrowserConfig(
        browser_type="chromium",
        headless=False,
        verbose=True,
    )

    # Crawl4AI 自動捲動頁面，取代 Selenium 手寫的 while + sleep。
    movie_config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        check_robots_txt=True,
        wait_for=f"css:{MOVIE_SELECTOR}",
        wait_for_timeout=10000,
        scan_full_page=True,
        scroll_delay=3.0,
        max_scroll_steps=80,
        delay_before_return_html=1.0,
        page_timeout=60000,
    )

    # 使用相同 session_id 保留目前的電影詳細頁面。
    session_id = "movie_reviews"

    # 用文字辨識「網友短評」，避免依賴分頁位置。
    wait_for_tab = """
    js:() => Array.from(
        document.querySelectorAll('a.ltcp-link.tabLink.movie')
    ).some(tab => tab.textContent.includes('網友短評'))
    """.strip()

    detail_config = CrawlerRunConfig(
        session_id=session_id,
        js_only=False,
        cache_mode=CacheMode.BYPASS,
        check_robots_txt=True,
        wait_for=wait_for_tab,
        wait_for_timeout=10000,
        page_timeout=60000,
    )

    # 如果短評分頁沒有可直接前往的網址，才在原本分頁觸發 click()。
    click_review_tab = """
    (() => {
        const tab = Array.from(
            document.querySelectorAll('a.ltcp-link.tabLink.movie')
        ).find(tab => tab.textContent.includes('網友短評'));

        if (!tab) {
            throw new Error('找不到網友短評分頁');
        }

        tab.click();
    })();
    """

    review_config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        check_robots_txt=True,
        wait_for=f"css:{REVIEW_SELECTOR}",
        wait_for_timeout=10000,
        scan_full_page=True,
        scroll_delay=3.0,
        max_scroll_steps=80,
        delay_before_return_html=1.0,
        page_timeout=60000,
    )

    click_config = CrawlerRunConfig(
        session_id=session_id,
        js_only=True,
        cache_mode=CacheMode.BYPASS,
        check_robots_txt=True,
        # 先點擊，接著等待評論元素，再捲動及取得 HTML。
        js_code_before_wait=click_review_tab,
        wait_for=f"css:{REVIEW_SELECTOR}",
        wait_for_timeout=10000,
        scan_full_page=True,
        scroll_delay=3.0,
        max_scroll_steps=80,
        delay_before_return_html=1.0,
        page_timeout=60000,
    )

    all_reviews_data = []
    movie_list = []

    # 相當於 Selenium 建立 driver；離開 async with 時自動關閉。
    async with AsyncWebCrawler(config=browser_config) as crawler:
        # 第一階段：爬取現正上映電影清單。
        print("正在爬取現正上映的電影清單...")
        result = await crawler.arun(url=URL, config=movie_config)

        if not result.success:
            print(f"電影清單爬取失敗：{result.error_message}")
            return movie_list, pd.DataFrame(
                columns=["電影名稱", "評分", "評論"]
            )

        movie_list = parse_movie_list(result.html, result.url or URL)
        print(f"電影清單共取得 {len(movie_list)} 筆")

        # 第二階段：逐部電影爬取網友短評。
        for movie in movie_list:
            movie_name = movie["title"]
            individual_link = movie["showtime_url"]
            print(f"\n正在爬取電影：{movie_name}...")

            try:
                detail_result = await crawler.arun(
                    url=individual_link,
                    config=detail_config,
                )

                if not detail_result.success:
                    print(f"無法開啟電影分頁：{detail_result.error_message}")
                    continue

                detail_soup = bs(detail_result.html, "html.parser")
                review_tab = next(
                    (
                        tab for tab in detail_soup.select(TAB_SELECTOR)
                        if "網友短評" in tab.get_text(" ", strip=True)
                    ),
                    None,
                )

                if review_tab is None:
                    print(f"電影 {movie_name} 找不到網友短評分頁")
                    continue

                href = (review_tab.get("href") or "").strip()
                detail_url = detail_result.url or individual_link

                # a 標籤具備獨立網址：直接前往短評頁，較簡單且穩定。
                review_url = urljoin(detail_url, href) if href else ""
                if (
                    href
                    and not href.lower().startswith(("javascript:", "#"))
                    and review_url != detail_url
                    and review_url.startswith(("http://", "https://"))
                ):
                    review_result = await crawler.arun(
                        url=review_url,
                        config=review_config,
                    )
                else:
                    # JavaScript 分頁：保留同一瀏覽器 session 並點擊。
                    review_result = await crawler.arun(
                        url=detail_url,
                        config=click_config,
                    )

                if not review_result.success:
                    print(
                        f"短評未載入、沒有評論或爬取失敗："
                        f"{review_result.error_message}"
                    )
                    continue

                reviews = parse_reviews(review_result.html, movie_name)
                all_reviews_data.extend(reviews)
                print(f"電影 {movie_name} 新增 {len(reviews)} 則評論")

            except Exception as e:
                print(f"電影 {movie_name} 處理失敗，跳過：{e}")
                continue

            # 控制逐部電影爬取的頻率，避免網站負擔。
            finally:
                await asyncio.sleep(1)

    df = pd.DataFrame(
        all_reviews_data,
        columns=["電影名稱", "評分", "評論"],
    )

    return movie_list, df


if __name__ == "__main__":
    movie_list, df = asyncio.run(main())

    print(f"\n共取得 {len(movie_list)} 部電影、{len(df)} 則評論")
    print(df.head(10).to_string(index=False))

    # 如需輸出 CSV，可解除下一行註解。
    # df.to_csv("movie_reviews.csv", index=False, encoding="utf-8-sig")
