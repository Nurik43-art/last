"""End-to-end check of the whole app in a real browser (Playwright).

Usage (API on :8000 with demo data, frontend served on :5500):
    pip install playwright && python -m playwright install chromium
    uvicorn app.main:app --port 8000            # with SEED_DEMO_DATA / python -m scripts.seed
    python -m http.server 5500 -d frontend
    python e2e/run_e2e.py http://127.0.0.1:5500/ e2e/screenshots

Works against the deployed site too: python e2e/run_e2e.py https://campus-share-web.onrender.com/
"""
import base64
import os
import re
import sys
import time

from playwright.sync_api import expect, sync_playwright

WEB = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5500/"
SHOTS = sys.argv[2] if len(sys.argv) > 2 else "e2e/screenshots"
os.makedirs(SHOTS, exist_ok=True)
suffix = str(int(time.time()))[-6:]
NEW_EMAIL = f"aruzhan{suffix}@uni.edu.kz"
NEW_SID = "24" + suffix + "9"
ITEM_TITLE = f"TI-84 Plus graphing calculator {suffix}"

problems = []
# A real 1x1 PNG for the photo upload check.
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def log(msg):
    print("✔", msg, flush=True)


with sync_playwright() as p:
    chrome = os.environ.get("CHROME_PATH")  # optional: use an installed Chrome
    browser = p.chromium.launch(executable_path=chrome) if chrome else p.chromium.launch()
    ctx = browser.new_context(viewport={"width": 1366, "height": 900})
    page = ctx.new_page()
    page.on("dialog", lambda d: d.accept())
    # 401/409 responses are expected in the negative scenarios below; anything else is a bug.
    expected = re.compile(r"status of (40[19]|429)|fonts\.g")
    page.on("console", lambda m: m.type == "error" and not expected.search(m.text) and problems.append(f"console: {m.text}"))
    page.on("pageerror", lambda e: problems.append(f"pageerror: {e}"))

    def goto(hash_path):
        page.goto(WEB + "#" + hash_path)

    def logout():
        page.click("#logout-btn")
        expect(page.locator("#nav-user")).to_contain_text("Log in")

    def login(email, password):
        goto("/login")
        page.fill("#login-email", email)
        page.fill("#login-password", password)
        page.click("#login-form [type=submit]")
        expect(page.locator("#logout-btn")).to_be_visible()

    # 1. Public catalog loaded from PostgreSQL through the API
    goto("/")
    expect(page.locator(".item-card").first).to_be_visible()
    expect(page.locator("#results")).to_contain_text("Introduction to Algorithms")
    page.wait_for_timeout(1800)
    page.screenshot(path=f"{SHOTS}/01_catalog.png", full_page=True)
    log("catalog shows seeded item from PostgreSQL")

    # filters
    page.fill("#f-search", "no-such-item-xyz")
    expect(page.locator("#results")).to_contain_text("Nothing matches")
    page.click("#filters [type=reset]")
    expect(page.locator(".item-card").first).to_be_visible()
    page.select_option("#f-category", "sports")
    expect(page.locator("#results")).to_contain_text("Football")
    page.click("#filters [type=reset]")
    log("filters call GET /items with query params")

    # v4: sorting is reflected in the URL and changes the order
    page.select_option("#f-sort", "deposit_desc")
    expect(page).to_have_url(re.compile(r"sort=deposit_desc"))
    expect(page.locator(".item-card__title").first).to_contain_text("Yamaha")
    page.select_option("#f-sort", "newest")
    log("v4: catalog sorting (GET /items?sort=)")

    # v4: dark theme toggle is remembered
    page.click("#theme-btn")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.screenshot(path=f"{SHOTS}/01b_catalog_dark.png")
    page.click("#theme-btn")
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    log("v4: dark theme toggle persists across reloads")

    # v4: brute-force protection -> 429 after 5 wrong passwords
    goto("/login")
    for _ in range(6):
        page.fill("#login-email", f"nobody{suffix}@uni.edu.kz")
        page.fill("#login-password", "wrong-password")
        page.click("#login-form [type=submit]")
        expect(page.locator("#login-form .form-error")).to_be_visible()
        page.wait_for_timeout(150)
    expect(page.locator("#login-form .form-error")).to_contain_text("Too many failed login attempts")
    log("v4: login rate limiting returns 429 with a readable message")

    # 2. Protected page without token -> redirected to login
    goto("/bookings")
    expect(page).to_have_url(re.compile(r"#/login\?next="))
    log("protected route redirects to login")

    # 3. Wrong password -> 401 message
    page.fill("#login-email", "dana@uni.edu.kz")
    page.fill("#login-password", "wrong-password")
    page.click("#login-form [type=submit]")
    expect(page.locator("#login-form .form-error")).to_contain_text("Invalid email or password")
    page.screenshot(path=f"{SHOTS}/02_login_error.png")
    log("401 from API shown in the form")

    # 4. Register -> validation errors, then success + auto login
    goto("/register")
    page.fill("#reg-name", "Aruzhan Sadykova")
    page.fill("#reg-email", NEW_EMAIL)
    page.fill("#reg-student", "123")
    page.fill("#reg-password", "Secret123!")
    page.fill("#reg-confirm", "Different1!")
    page.click("#register-form [type=submit]")
    expect(page.locator("#register-form .field-error")).to_have_count(2)
    page.screenshot(path=f"{SHOTS}/03_register_validation.png")
    page.fill("#reg-student", NEW_SID)
    page.fill("#reg-confirm", "Secret123!")
    page.click("#register-form [type=submit]")
    expect(page.locator("#logout-btn")).to_be_visible()
    expect(page.locator("#nav-user")).to_contain_text("Aruzhan")
    log("registration + automatic login with JWT")

    # 5. Duplicate registration -> 409 shown on the field
    logout()
    goto("/register")
    page.fill("#reg-name", "Someone Else")
    page.fill("#reg-email", NEW_EMAIL)
    page.fill("#reg-student", "240199999")
    page.fill("#reg-password", "Secret123!")
    page.fill("#reg-confirm", "Secret123!")
    page.click("#register-form [type=submit]")
    expect(page.locator("#register-form .field-error")).to_contain_text("already exists")
    log("409 duplicate email shown next to the field")

    # 6. Create an item
    login(NEW_EMAIL, "Secret123!")
    goto("/items/new")
    page.fill("#i-title", ITEM_TITLE)
    page.fill("#i-desc", "Works perfectly, comes with a USB cable and a case.")
    page.select_option("#i-cat", "calculators")
    page.select_option("#i-cond", "like_new")
    page.fill("#i-dep", "3000")
    page.click("#item-form [type=submit]")
    expect(page.locator("h1")).to_have_text(ITEM_TITLE)
    item_url = page.url
    expect(page.locator("#delete-item")).to_be_visible()
    page.screenshot(path=f"{SHOTS}/04_item_owner.png", full_page=True)
    log("item created (owner taken from JWT)")

    # v4: photo upload (resized in the browser, stored in PostgreSQL)
    page.set_input_files("#photo-input", files=[{"name": "calc.png", "mimeType": "image/png", "buffer": PNG}])
    expect(page.locator(".detail__cover img")).to_be_visible()
    src = page.locator(".detail__cover img").get_attribute("src")
    assert "/image?v=" in src, src
    log("v4: photo uploaded and served from /items/{id}/image")

    goto("/my-items")
    expect(page.locator("#mine")).to_contain_text(ITEM_TITLE)
    log("My items uses GET /items?owner_id=")

    # 7. Another user books it
    logout()
    login("dana@uni.edu.kz", "StudentPass123!")
    page.goto(item_url)
    expect(page.locator("#delete-item")).to_have_count(0)
    # v4: favorite + calendar
    page.click(".detail__media .heart")
    expect(page.locator(".detail__media .heart")).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".cal__day.is-edge").first).to_be_visible()
    log("v4: availability calendar shows the selected dates; item saved to favorites")
    page.fill("#b-purpose", "x")
    page.click("#booking-form [type=submit]")
    expect(page.locator("#booking-form .field-error")).to_be_visible()
    page.fill("#b-purpose", "Calculus II final exam")
    page.screenshot(path=f"{SHOTS}/05_booking_form.png", full_page=True)
    page.click("#booking-form [type=submit]")
    expect(page).to_have_url(re.compile(r"#/bookings$"))
    # Overdue loans are listed first, so look the new booking up by its title.
    expect(page.locator(".booking", has_text=ITEM_TITLE).first.locator(".stamp")).to_have_text("Pending")
    log("booking created by second user (status pending)")

    # v4: the requested dates are now marked on the calendar
    page.goto(item_url)
    expect(page.locator(".cal__day.is-pending").first).to_be_visible()
    log("v4: calendar marks requested days (GET /items/{id}/availability)")

    goto("/favorites")
    expect(page.locator("#saved")).to_contain_text(ITEM_TITLE)
    log("v4: favorites page lists the saved item")

    # v4: chat with the owner
    goto("/bookings")
    page.locator(".booking", has_text=ITEM_TITLE).first.locator("a[href$='/chat']").click()
    page.fill("#chat-input", "Hi! Can I pick it up at the library at 3 pm?")
    page.keyboard.press("Enter")
    expect(page.locator(".msg--mine")).to_contain_text("library at 3 pm")
    log("v4: borrower sends a chat message")

    # admin page is forbidden for normal users
    goto("/admin")
    expect(page.locator("#view")).to_contain_text("Admins only")
    log("non-admin cannot open admin page")

    # 8. Owner approves then marks returned
    logout()
    login(NEW_EMAIL, "Secret123!")
    # v4: notifications bell
    expect(page.locator("#bell-badge")).to_be_visible()
    page.click("#bell-btn")
    expect(page.locator("#bell-list")).to_contain_text("wants to borrow")
    expect(page.locator("#bell-list")).to_contain_text("library at 3 pm")
    page.screenshot(path=f"{SHOTS}/05b_notifications.png")
    page.locator("#bell-list .bell__item", has_text="library at 3 pm").click()
    expect(page.locator(".chat__log")).to_contain_text("library at 3 pm")
    page.fill("#chat-input", "Sure, see you there!")
    page.click("#chat-form [type=submit]")
    expect(page.locator(".msg--mine")).to_contain_text("see you there")
    page.screenshot(path=f"{SHOTS}/05c_chat.png")
    log("v4: owner gets notifications and replies in the chat")
    goto("/bookings")
    row = page.locator(".booking", has_text=ITEM_TITLE).first
    row.locator("[data-action=approved]").click()
    expect(row.locator(".stamp")).to_have_text("Approved")
    page.screenshot(path=f"{SHOTS}/06_bookings_owner.png", full_page=True)
    row.locator("[data-action=returned]").click()
    expect(row.locator(".stamp")).to_have_text("Returned")
    log("owner approved and marked returned")

    # 9. Borrower reviews
    logout()
    login("dana@uni.edu.kz", "StudentPass123!")
    goto("/bookings")
    row = page.locator(".booking", has_text=ITEM_TITLE).first
    row.locator("[data-review]").click()
    row.locator("label[title='4 of 5']").click()
    row.locator("textarea").fill("Very kind lender, calculator works great.")
    page.screenshot(path=f"{SHOTS}/07_review_form.png", full_page=True)
    row.locator("[type=submit]").click()
    expect(row).to_contain_text("Reviewed")
    page.goto(item_url)
    expect(page.locator(".reviews")).to_contain_text("Very kind lender")
    expect(page.locator(".facts")).to_contain_text("4.0")
    log("review saved and owner rating updated")

    # v4: public lender profile (no email / student id)
    page.locator(".facts a[href^='#/users/']").click()
    expect(page.locator(".lender")).to_contain_text("Aruzhan")
    expect(page.locator("#view")).to_contain_text("Very kind lender")
    expect(page.locator("#view")).not_to_contain_text(NEW_EMAIL)
    log("v4: public lender profile with reviews, without private data")

    # 10. Delete with history -> 409 handled
    logout()
    login(NEW_EMAIL, "Secret123!")
    page.goto(item_url)
    page.click("#delete-item")
    expect(page.locator(".toast--error")).to_contain_text("booking history")
    log("409 on delete shown as a readable message")

    # 11. Profile edit
    goto("/profile")
    page.fill("#p-name", "Aruzhan S.")
    page.click("#profile-form [type=submit]")
    expect(page.locator(".profile__card h2")).to_have_text("Aruzhan S.")
    log("profile updated via PATCH /users/{id}")

    # 12. Admin
    logout()
    login("admin@uni.edu.kz", "AdminPass123!")
    goto("/admin")
    expect(page.locator(".table")).to_contain_text(NEW_EMAIL)
    user_row = page.locator("tr", has_text=NEW_EMAIL)
    user_row.locator("[data-field=is_active]").uncheck()
    expect(page.locator(".toast--success").last).to_contain_text("deactivated")
    page.screenshot(path=f"{SHOTS}/08_admin.png", full_page=True)
    page.locator("tr", has_text=NEW_EMAIL).locator("[data-field=is_active]").check()
    log("admin manages users")

    # v4: statistics dashboard
    goto("/dashboard")
    expect(page.locator(".tiles")).to_contain_text("overdue loans")
    expect(page.locator(".chart")).to_be_visible()
    expect(page.locator(".leaders")).to_contain_text("Aruzhan")
    page.screenshot(path=f"{SHOTS}/08b_dashboard.png", full_page=True)
    log("v4: admin dashboard with charts (GET /stats/overview)")

    # 13. Expired / tampered token -> logged out gracefully
    page.evaluate("localStorage.setItem('campusshare.token', 'not-a-real-token')")
    goto("/bookings")
    page.reload()
    expect(page).to_have_url(re.compile(r"#/login"))
    log("invalid token -> session cleared, redirected to login")

    # 14. Mobile layout
    m = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True)
    mp = m.new_page()
    mp.goto(WEB + "#/")
    expect(mp.locator(".item-card").first).to_be_visible()
    mp.screenshot(path=f"{SHOTS}/09_mobile.png", full_page=True)
    mp.goto(item_url)
    expect(mp.locator("h1")).to_be_visible()
    mp.screenshot(path=f"{SHOTS}/10_mobile_item.png", full_page=True)
    log("mobile layout renders")

    browser.close()

if problems:
    print("\nPROBLEMS:")
    for p_ in problems:
        print(" -", p_)
    sys.exit(1)
print("\nALL E2E CHECKS PASSED")
