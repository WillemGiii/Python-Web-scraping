from playwright.sync_api import (
    sync_playwright,
    TimeoutError as PlaywrightTimeoutError,
    Error as PlaywrightError
)

from urllib.parse import urljoin
import pandas as pd


# ==============================================
# 1. 定義完整星星與半顆星星的 SVG Path
# ==============================================

FULL_STAR_PATH = 'M12 18.344l-5.81 3.609c-.147.091-.34.046-.43-.1-.043-.07-.057-.152-.04-.23l1.469-6.96-5.09-4.736c-.126-.118-.133-.316-.016-.442.052-.056.122-.091.198-.099l6.746-.68 2.684-6.513c.066-.16.249-.235.408-.17.077.032.138.094.17.17l2.684 6.514 6.746.68c.172.017.297.17.28.342-.008.075-.043.146-.099.198l-5.09 4.736 1.47 6.96c.036.169-.072.334-.24.37-.08.017-.161.002-.23-.04L12 18.343z'

HALF_STAR_PATH = 'M12.12 2.024c.076.031.137.093.169.17l2.684 6.513 6.746.68c.172.017.297.17.28.342-.008.075-.043.146-.099.198l-5.09 4.736 1.47 6.96c.036.169-.072.334-.24.37-.08.017-.161.002-.23-.04L12 18.343l-5.81 3.61c-.147.091-.34.046-.43-.1-.043-.07-.057-.152-.04-.23l1.469-6.96-5.09-4.736c-.126-.118-.133-.316-.016-.442.052-.056.122-.091.198-.099l6.746-.68 2.684-6.513c.066-.16.249-.235.408-.17zM12 6.463v9.651l3.662 2.275-.925-4.383 3.316-3.086-4.398-.443L12 6.463z'


# ==============================================
# 2. 定義自動捲動網頁函式
# ==============================================

def scroll_to_bottom(page, item_selector, max_rounds=100):

    # 取得目前網頁高度
    last_height = page.evaluate("document.body.scrollHeight")

    # 取得目前資料筆數
    last_count = page.locator(item_selector).count()

    stable_count = 0

    for _ in range(max_rounds):

        # 捲動至網頁底部
        page.evaluate(
            "window.scrollTo(0, document.body.scrollHeight)"
        )

        # 等待 JavaScript 載入更多資料（毫秒）
        page.wait_for_timeout(3000)

        # 重新取得網頁高度與資料筆數
        new_height = page.evaluate("document.body.scrollHeight")
        new_count = page.locator(item_selector).count()

        # 判斷是否有新的資料載入
        if new_height == last_height and new_count == last_count:
            stable_count += 1
        else:
            stable_count = 0

        # 連續兩次沒有變化才停止捲動
        if stable_count >= 2:
            print("已抵達頁面底部")
            break

        # 更新比較基準
        last_height = new_height
        last_count = new_count

    else:
        print("已達最大捲動次數")


# ==============================================
# 3. 定義取得非必要欄位的函式
# ==============================================

def get_optional_text(element, selector, default):

    target = element.locator(selector).first

    if target.count() > 0:
        return target.inner_text().strip()

    return default


# ==============================================
# 4. 建立存放電影與評論資料的容器
# ==============================================

movie_list = []
all_reviews_data = []


# ==============================================
# 5. 啟動 Playwright
# ==============================================

with sync_playwright() as p:

    # 啟動 Chromium 瀏覽器
    browser = p.chromium.launch(
        headless=False,
        args=[
            "--start-maximized",
            "--disable-popup-blocking"
        ]
    )

    # 建立獨立瀏覽器工作階段，類似無痕模式
    context = browser.new_context(
        no_viewport=True
    )

    # 建立新的瀏覽器分頁
    page = context.new_page()

    # 設定預設元素操作等待時間為 10 秒
    page.set_default_timeout(10000)

    # 設定網頁導覽等待時間為 30 秒
    page.set_default_navigation_timeout(30000)

    try:

        # ======================================
        # 6. 前往電影清單頁面
        # ======================================

        page.goto(
            "https://today.line.me/tw/v2/movie/incinemas/playing",
            wait_until="domcontentloaded"
        )

        movie_selector = "div.detailRankingItem.css-er84rx"

        # 等待第一筆電影資料出現
        page.locator(movie_selector).first.wait_for(
            state="visible"
        )

        # 自動捲動網頁
        scroll_to_bottom(page, movie_selector)

        # 取得所有電影元素
        movie_list_whole = page.locator(movie_selector).all()

        print(f"共找到 {len(movie_list_whole)} 部電影")


        # ======================================
        # 7. 擷取電影資訊
        # ======================================

        for i, element in enumerate(movie_list_whole):

            try:

                # 取得電影標題
                title = element.locator(
                    "h2.rankingItemHeader-title.header"
                ).first.inner_text().strip()

                # 取得評分
                score = get_optional_text(
                    element,
                    "span.iconInfo-text",
                    "無評分資訊"
                )

                # 取得電影分級
                content_rating = get_optional_text(
                    element,
                    "span.css-y8as7l",
                    "無分級資訊"
                )

                # 取得時刻表連結
                showtime_url = element.locator(
                    "div.rankingItemAction > a.ltcp-link"
                ).first.get_attribute("href")

                # 確認必要資料是否完整
                if not title or not showtime_url:
                    print(f"第 {i+1} 筆電影資訊不完整，跳過")
                    continue

                # 將相對網址轉換為完整網址
                showtime_url = urljoin(page.url, showtime_url)

            except PlaywrightError as e:

                print(f"第 {i+1} 筆電影資訊有誤：{e}")
                continue

            print(
                f"{i+1}, {title}, "
                f"評分:{score}, "
                f"分級:{content_rating}, "
                f"場次連結:{showtime_url}"
            )

            # 將電影資訊整理成 Dictionary
            movie_list.append({
                "title": title,
                "Score": score,
                "Content Rating": content_rating,
                "showtime_url": showtime_url
            })


        # ======================================
        # 8. 逐一爬取電影詳細頁面
        # ======================================

        for element in movie_list:

            individual_link = element["showtime_url"]
            movie_name = element["title"]

            print(f"正在爬取電影：{movie_name}...")

            try:

                # 前往電影詳細頁面
                page.goto(
                    individual_link,
                    wait_until="domcontentloaded"
                )

                # 網友短評分頁的 CSS Selector
                tab_selector = "a.ltcp-link.tabLink.movie"

                # 利用文字篩選，找到網友短評分頁
                review_tab = page.locator(
                    tab_selector
                ).filter(
                    has_text="網友短評"
                )

                # Playwright 會自動等待元素可以點擊
                review_tab.first.click()

            except PlaywrightTimeoutError:

                print(f"{movie_name}：等待網友短評分頁逾時")
                continue

            except PlaywrightError as e:

                print(f"{movie_name}：無法進入網友短評，原因：{e}")
                continue


            # ==================================
            # 9. 等待評論載入並自動捲動
            # ==================================

            comment_selector = "div.css-1wyj4s8"

            try:

                # 等待第一則評論出現在 DOM 中
                page.locator(comment_selector).first.wait_for(
                    state="attached"
                )

            except PlaywrightTimeoutError:

                print(f"{movie_name}：沒有評論或評論尚未載入")
                continue

            # 自動捲動網頁，載入更多評論
            scroll_to_bottom(page, comment_selector)

            # 取得所有評論元素
            comment_list_whole = page.locator(
                comment_selector
            ).all()

            print(f"找到 {len(comment_list_whole)} 則評論")


            # ==================================
            # 10. 擷取每則評論的星級及文字
            # ==================================

            for comment_node in comment_list_whole:

                try:

                    # 取得所有代表星星的 SVG Path 元素
                    star_paths = comment_node.locator(
                        "div.ratingStar path"
                    ).all()

                    star = 0

                    # 計算完整星星與半顆星星
                    for path in star_paths:

                        path_data = path.get_attribute("d")

                        if path_data == FULL_STAR_PATH:
                            star += 1

                        elif path_data == HALF_STAR_PATH:
                            star += 0.5

                    # 取得評論文字
                    comment_text = comment_node.locator(
                        "span.css-12gpsi, span.css-xcrf5c"
                    ).first.inner_text()

                    # 移除換行符號
                    comment_text = comment_text.replace(
                        "\n", " "
                    ).strip()

                    # 將評論整理成 Dictionary
                    all_reviews_data.append({
                        "電影名稱": movie_name,
                        "評分": star,
                        "評論": comment_text
                    })

                except PlaywrightError:

                    print(f"{movie_name}：某則評論不完整，跳過")
                    continue

    finally:

        # 關閉瀏覽器工作階段
        context.close()

        # 關閉瀏覽器
        browser.close()


# ==============================================
# 11. 將評論資料轉換為 Pandas DataFrame
# ==============================================

df = pd.DataFrame(
    all_reviews_data,
    columns=["電影名稱", "評分", "評論"]
)

print(df)

if __name__ == "__main__":