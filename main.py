"""SkillLink - Connecting Skills to Opportunities.
Premium corporate UI (NEMSU blue / white / gold). Logic lives in db.py, matching.py, heap.py."""
import asyncio
import base64
import os
import threading
import time

import flet as ft
import db
import seed
from matching import build_skill_table, find_top_matches, browse

# ====================================================================== THEME
PALETTES = {
    "light": dict(BG="#F5F7FA", SURFACE="#FFFFFF", SURFACE2="#EAF2FA", FIELD="#F5F7FA",
                  TEXT="#263238", MUTED="#5F7285", NAVY="#123B70", PRIMARY="#1D5FA7",
                  GOLD="#F4C542", BORDER="#E1E8F0", SIDE="#C9D8EC", LINK="#1D5FA7"),
    "dark": dict(BG="#0A1A31", SURFACE="#10264A", SURFACE2="#17335E", FIELD="#17335E",
                 TEXT="#EAF2FA", MUTED="#9DB2CC", NAVY="#081427", PRIMARY="#2F7AC7",
                 GOLD="#F4C542", BORDER="#1D3A66", SIDE="#B5C7E0", LINK="#7DB3F0"),
}
BG = SURFACE = SURFACE2 = FIELD = TEXT = MUTED = NAVY = PRIMARY = GOLD = BORDER = SIDE = LINK = ""
NAVY_FIXED = "#123B70"   # text that sits on gold must always be deep navy
WHITE = "#FFFFFF"
THEME_FILE = "theme.txt"


def apply_palette(name):
    globals().update(PALETTES[name])


def load_mode():
    try:
        with open(THEME_FILE) as f:
            m = f.read().strip()
        return m if m in PALETTES else "light"
    except OSError:
        return "light"


def save_mode(m):
    try:
        with open(THEME_FILE, "w") as f:
            f.write(m)
    except OSError:
        pass


apply_palette("light")

Opt = getattr(ft.dropdown, "Option", None) if hasattr(ft, "dropdown") else None
Opt = Opt or getattr(ft, "DropdownOption")
CENTER = ft.MainAxisAlignment.CENTER
START = ft.MainAxisAlignment.START
END = ft.MainAxisAlignment.END
VCENTER = ft.CrossAxisAlignment.CENTER


# ====================================================================== COMPONENTS
def I(name):
    """Material icon by name; falls back to a dot if this Flet version lacks it."""
    return getattr(ft.Icons, name, None) or ft.Icons.CIRCLE


def make_border(color, width=1):
    for build in (lambda: ft.Border.all(width, color), lambda: ft.border.all(width, color)):
        try:
            return build()
        except Exception:
            pass
    return None


def T(value, size=14, bold=False, color=None, **kw):
    return ft.Text(value, size=size, color=color or TEXT,
                   weight=ft.FontWeight.BOLD if bold else ft.FontWeight.NORMAL, **kw)


def card(content, padding=20, width=None, bg=None, **kw):
    return ft.Container(content=content, bgcolor=bg or SURFACE, border_radius=14, padding=padding,
                        width=width, border=make_border(BORDER), **kw)


def button(label, on_click, kind="primary", width=None, icon=None, pad=12):
    bg, fg = {"primary": (PRIMARY, WHITE), "gold": (GOLD, NAVY_FIXED),
              "soft": (SURFACE2, TEXT), "navy": (NAVY, WHITE)}[kind]
    parts = ([ft.Icon(I(icon), color=fg, size=16)] if icon else []) + [T(label, 13, True, fg)]
    return ft.Container(content=ft.Row(parts, alignment=CENTER, spacing=6), bgcolor=bg,
                        border_radius=10, padding=pad, width=width, on_click=on_click, ink=True)


def icon_button(icon, on_click, tip=None):
    return ft.Container(content=ft.Icon(I(icon), color=LINK, size=18), bgcolor=SURFACE2,
                        border_radius=8, padding=8, on_click=on_click, ink=True, tooltip=tip)


def link(label, on_click, size=13):
    return ft.Container(content=T(label, size, True, LINK), on_click=on_click, padding=4)


def field(label, width=None, **kw):
    return ft.TextField(label=label, width=width, filled=True, bgcolor=FIELD, border_radius=10,
                        border_color=BORDER, focused_border_color=PRIMARY, color=TEXT,
                        label_style=ft.TextStyle(color=MUTED), **kw)


def dropdown(label, options, value=None, width=None):
    try:
        return ft.Dropdown(label=label, options=options, value=value, width=width, bgcolor=FIELD,
                           border_radius=10, border_color=BORDER, focused_border_color=PRIMARY)
    except TypeError:
        return ft.Dropdown(label=label, options=options, value=value, width=width)


def icon_circle(icon, bg, fg, size=44):
    return ft.Container(content=ft.Row([ft.Icon(I(icon), color=fg, size=size * 0.5)], alignment=CENTER),
                        width=size, height=size, border_radius=size // 2, bgcolor=bg)


PHOTOS = {"get": None}                 # set in main(): user id -> photo bytes (or None)


def photo_image(data, size):
    """A round profile photo. Flet 0.8x takes a base64 string in `src`; older versions use `src_base64`."""
    b64 = base64.b64encode(data).decode()
    fit = getattr(ft, "BoxFit", None) or getattr(ft, "ImageFit", None)
    for kw in ({"src": b64}, {"src_base64": b64}):
        try:
            return ft.Image(width=size, height=size, fit=fit.COVER, border_radius=size // 2, **kw)
        except Exception:
            continue
    return None


def preview_image(data, size=72):
    """Small fixed-size thumbnail of a delivered image (same Image options as the profile photo)."""
    b64 = base64.b64encode(data).decode()
    fit = getattr(ft, "BoxFit", None) or getattr(ft, "ImageFit", None)
    for kw in ({"src": b64}, {"src_base64": b64}):
        try:
            return ft.Image(width=size, height=size, fit=fit.COVER, border_radius=10, **kw)
        except Exception:
            continue
    return None


def avatar(name, size=44, uid=None):
    data = PHOTOS["get"](uid) if (uid and PHOTOS["get"]) else None
    img = photo_image(data, size) if data else None
    if img is not None:
        return ft.Container(content=img, width=size, height=size, border_radius=size // 2)
    return ft.Container(content=ft.Row([T(name[:1].upper(), size * 0.42, True, WHITE)], alignment=CENTER),
                        width=size, height=size, border_radius=size // 2, bgcolor=PRIMARY)


def stars(rating, size=16):
    icons = []
    for i in range(1, 6):
        if rating >= i - 0.25:
            ic = ft.Icons.STAR
        elif rating >= i - 0.75:
            ic = ft.Icons.STAR_HALF
        else:
            ic = ft.Icons.STAR_BORDER
        icons.append(ft.Icon(ic, color=GOLD, size=size))
    return ft.Row(icons, spacing=0)


def rating_line(rating, count=None, size=15):
    label = f"{rating:.2f}" + (f"  ({count})" if count is not None else "")
    return ft.Row([stars(rating, size), T(label, 12, color=MUTED)], spacing=6)


def pill(text, bg, fg):
    return ft.Container(content=T("  " + text + "  ", 11, True, fg), bgcolor=bg,
                        border_radius=20, padding=5)


def status_badge(j):
    s = j["status"]
    if s == "pending":
        return pill("Pending", GOLD, NAVY_FIXED)
    if s == "accepted":
        return pill("Accepted", PRIMARY, WHITE)
    if s == "declined":
        return pill("Declined", BORDER, MUTED)
    return pill("Completed", NAVY, WHITE)


def score_badge(score):
    return ft.Container(content=ft.Column([T(f"{score:.0f}", 22, True, WHITE),
                                           T("MATCH", 9, True, GOLD)], spacing=0,
                                          horizontal_alignment=VCENTER, alignment=CENTER),
                        width=68, height=68, border_radius=34, bgcolor=NAVY)


def score_bar(score, width=140):
    return ft.Container(
        content=ft.Container(width=max(4, width * score / 100), height=6, bgcolor=GOLD, border_radius=3),
        width=width, height=6, bgcolor=SURFACE2, border_radius=3)


def stat_tile(icon, label, value, width=230):
    return card(ft.Row([icon_circle(icon, SURFACE2, LINK, 46),
                        ft.Column([T(str(value), 24, True), T(label, 12, color=MUTED)], spacing=0)],
                       spacing=14), width=width)


def chip_btn(label, active, on_click):
    return ft.Container(content=T("  " + label + "  ", 13, True, WHITE if active else TEXT),
                        bgcolor=PRIMARY if active else SURFACE, border=None if active else make_border(BORDER),
                        border_radius=20, padding=9, on_click=on_click, ink=True)


def notice_box(text, ok=True):
    return ft.Container(content=ft.Row([ft.Icon(I("CHECK_CIRCLE" if ok else "INFO_OUTLINE"), color=LINK, size=18),
                                        T(text, 13)], spacing=8),
                        bgcolor=SURFACE2, border_radius=10, padding=12)


def empty_state(icon, title, text):
    return card(ft.Column([icon_circle(icon, SURFACE2, LINK, 54), T(title, 16, True),
                           T(text, 13, color=MUTED)], spacing=8, horizontal_alignment=VCENTER),
                padding=36)


def section_title(text, action=None):
    row = [T(text, 17, True), ft.Container(expand=True)]
    if action:
        row.append(action)
    return ft.Row(row)


def grid(controls, spacing=16):
    return ft.Row(controls, wrap=True, spacing=spacing, run_spacing=spacing)


def logo_row(dark_bg=True, size=22):
    tile = ft.Container(content=ft.Row([ft.Icon(I("LINK"), color=NAVY_FIXED, size=size)], alignment=CENTER),
                        width=size + 16, height=size + 16, border_radius=(size + 16) // 3.2, bgcolor=GOLD)
    return ft.Row([tile, T("Skill", size + 2, True, WHITE if dark_bg else TEXT),
                   T("Link", size + 2, True, GOLD if dark_bg else LINK)], spacing=2 + 6 * 0, alignment=START)


def table(headers, widths, rows):
    head = ft.Container(content=ft.Row([ft.Container(content=T(h, 12, True, MUTED), width=w)
                                        for h, w in zip(headers, widths)], spacing=0),
                        bgcolor=SURFACE2, border_radius=8, padding=12)
    body = [ft.Container(content=ft.Row([ft.Container(content=c, width=w) for c, w in zip(cells, widths)],
                                        spacing=0, vertical_alignment=VCENTER),
                         bgcolor=SURFACE if i % 2 == 0 else FIELD, border_radius=8, padding=10)
            for i, cells in enumerate(rows)]
    return ft.Row([ft.Column([head] + body, spacing=4)], scroll=ft.ScrollMode.AUTO)


def bar_chart(title, data, width=300):
    top = max([v for _, v in data] + [1])
    rows = [ft.Row([ft.Container(content=T(k, 12, color=MUTED), width=120),
                    ft.Container(content=ft.Container(width=max(4, 140 * v / top) if v else 0, height=10,
                                                      bgcolor=PRIMARY, border_radius=5),
                                 width=140, height=10, bgcolor=SURFACE2, border_radius=5),
                    T(str(v), 12, True)], spacing=10, vertical_alignment=VCENTER) for k, v in data]
    return card(ft.Column([T(title, 15, True)] + (rows or [T("No data yet.", 13, color=MUTED)]), spacing=12),
                width=width)


def skill_options():
    return [Opt(s) for s in db.SKILLS]


# ====================================================================== APP
def main(page: ft.Page):
    page.title = "SkillLink - NEMSU"
    page.padding = 0
    page.spacing = 0
    mode = {"v": load_mode()}
    ui = {"redraw": None, "key": None, "watch": None}
    con = db.connect()
    seed.seed_if_empty(con)               # first start on a new server: create the demo accounts
    photo_cache = {}

    def cached_photo(uid):
        if uid not in photo_cache:
            photo_cache[uid] = db.get_photo(con, uid)
        return photo_cache[uid]

    PHOTOS["get"] = cached_photo
    picker_box = {}

    def get_picker():
        if "p" not in picker_box:
            p = ft.FilePicker()
            try:
                page.services.append(p)          # Flet 0.8x
            except AttributeError:
                page.overlay.append(p)           # older Flet
            page.update()
            picker_box["p"] = p
        return picker_box["p"]

    def width():
        try:
            return float(getattr(page, "width", None) or 1200)
        except (TypeError, ValueError):
            return 1200.0

    def layout_key():
        w = width()
        return (w >= 860, w < 980, w < 700)

    def on_resize(e=None):
        if ui["redraw"] and layout_key() != ui["key"]:
            ui["redraw"]()

    for attr in ("on_resize", "on_resized"):      # name differs between Flet versions
        try:
            setattr(page, attr, on_resize)
        except Exception:
            pass

    def paint():
        apply_palette(mode["v"])
        page.theme_mode = ft.ThemeMode.DARK if mode["v"] == "dark" else ft.ThemeMode.LIGHT
        page.bgcolor = BG

    def toggle_theme(e=None):
        mode["v"] = "light" if mode["v"] == "dark" else "dark"
        save_mode(mode["v"])
        paint()
        ui["redraw"]()

    def theme_button():
        icon = "LIGHT_MODE" if mode["v"] == "dark" else "DARK_MODE"
        return ft.Container(content=ft.Icon(I(icon), color=LINK, size=20), bgcolor=SURFACE2,
                            border_radius=20, padding=8, on_click=toggle_theme, ink=True,
                            tooltip="Switch light / dark mode")

    paint()

    def say(slot, text, ok=False):
        slot.controls = [notice_box(text, ok)]
        page.update()

    # ------------------------------------------------------------ AUTH SCREENS
    def brand_panel():
        feats = [("VERIFIED", "Rated freelancers you can trust"),
                 ("BOLT", "Smart matching by rating and price"),
                 ("PAYMENTS_OUTLINED", "Affordable help from your own campus")]
        rows = [ft.Row([icon_circle(i, "#1D5FA7", GOLD, 36), T(t, 14, color=WHITE)], spacing=12)
                for i, t in feats]
        decor = [
            ft.Container(width=360, height=360, border_radius=180, bgcolor=GOLD, opacity=0.10, right=-110, top=-110),
            ft.Container(width=240, height=240, border_radius=120, bgcolor=WHITE, opacity=0.05, left=-80, bottom=60),
            ft.Container(width=90, height=6, border_radius=3, bgcolor=GOLD, left=56, bottom=48),
        ]
        content = ft.Container(content=ft.Column([
            logo_row(True, 26),
            ft.Container(height=36),
            T("Connecting Skills", 40, True, WHITE),
            T("to Opportunities.", 40, True, GOLD),
            ft.Container(height=6),
            T("The NEMSU marketplace where student freelancers meet clients who need their skills.",
              15, color=SIDE),
            ft.Container(height=18),
            *rows], alignment=CENTER, spacing=12), left=0, top=0, right=0, bottom=0, padding=56)
        return ft.Container(content=ft.Stack(decor + [content], expand=True), bgcolor=NAVY, expand=5)

    def auth_screen(form):
        ui["key"] = layout_key()
        page.controls.clear()
        page.scroll = None
        page.vertical_alignment = START
        page.horizontal_alignment = ft.CrossAxisAlignment.STRETCH
        wide = layout_key()[0]
        right = ft.Container(content=ft.Column([
            ft.Container(content=ft.Row([theme_button()], alignment=END), padding=16),
            ft.Column([form], expand=True, alignment=CENTER, horizontal_alignment=VCENTER)],
            expand=True), bgcolor=BG, expand=4)
        page.add(ft.Row(([brand_panel()] if wide else []) + [right], expand=True, spacing=0,
                        vertical_alignment=ft.CrossAxisAlignment.STRETCH))
        page.update()

    def show_login():
        ui["watch"] = None            # stop the notification checker
        ui["redraw"] = show_login
        username = field("Username", 360, prefix_icon=I("PERSON_OUTLINE"))
        password = field("Password", 360, password=True, can_reveal_password=True,
                         prefix_icon=I("LOCK_OUTLINE"))
        slot = ft.Column(spacing=0)

        def do_login(e=None):
            user = db.check_login(con, username.value or "", password.value or "")
            if not user:
                return say(slot, "Wrong username or password.")
            show_app(user)

        password.on_submit = do_login
        form = ft.Column([
            *([] if layout_key()[0] else [logo_row(False, 24), ft.Container(height=6)]),
            T("Welcome back", 28, True),
            T("Sign in to continue to your SkillLink workspace.", 14, color=MUTED),
            ft.Container(height=4), username, password, slot,
            button("Sign in", do_login, width=360, pad=15),
            ft.Row([T("New to SkillLink?", 13, color=MUTED), link("Create an account", lambda e: show_signup())],
                   alignment=CENTER, spacing=4),
        ], spacing=14, width=360)
        auth_screen(form)

    def show_signup():
        ui["watch"] = None
        ui["redraw"] = show_signup
        full = field("Full name", 360, prefix_icon=I("BADGE_OUTLINED"))
        username = field("Username", 360, prefix_icon=I("PERSON_OUTLINE"))
        password = field("Password (4+ characters)", 360, password=True, can_reveal_password=True,
                         prefix_icon=I("LOCK_OUTLINE"))
        slot = ft.Column(spacing=0)
        state = {"role": "client"}
        roles = ft.Row(spacing=16)

        def pick(role):
            state["role"] = role
            draw_roles()
            page.update()

        def role_card(role, title, sub, icon):
            on = state["role"] == role
            return ft.Container(content=ft.Column([
                ft.Row([ft.Icon(I(icon), color=GOLD if on else LINK, size=26), ft.Container(expand=True),
                        ft.Icon(I("CHECK_CIRCLE" if on else "RADIO_BUTTON_UNCHECKED"),
                                color=GOLD if on else MUTED, size=20)]),
                T(title, 15, True, WHITE if on else TEXT),
                T(sub, 12, color=SIDE if on else MUTED)], spacing=4),
                bgcolor=NAVY if on else FIELD, border=None if on else make_border(BORDER),
                border_radius=12, padding=14, width=172, on_click=lambda e: pick(role), ink=True)

        def draw_roles():
            roles.controls = [role_card("client", "Client", "I want to hire talent", "BUSINESS_CENTER"),
                              role_card("freelancer", "Freelancer", "I offer my skills", "BRUSH")]

        draw_roles()

        def do_signup(e=None):
            try:
                db.create_user(con, username.value or "", password.value or "",
                               full.value or "", state["role"])
            except ValueError as err:
                return say(slot, str(err))
            show_login()

        form = ft.Column([
            *([] if layout_key()[0] else [logo_row(False, 24), ft.Container(height=6)]),
            T("Create your account", 28, True),
            T("Join SkillLink as a client or a freelancer.", 14, color=MUTED),
            ft.Container(height=4), full, username, password,
            T("I am joining as", 13, True), roles, slot,
            button("Create account", do_signup, width=360, pad=15),
            ft.Row([T("Already have an account?", 13, color=MUTED),
                    link("Sign in", lambda e: show_login())], alignment=CENTER, spacing=4),
        ], spacing=14, width=360)
        auth_screen(form)

    # ------------------------------------------------------------ MAIN APP
    def show_app(user, tab=None):
        ui["redraw"] = lambda: show_app(user, current["tab"])
        ui["key"] = layout_key()
        page.controls.clear()
        page.scroll = None
        page.vertical_alignment = START
        page.horizontal_alignment = ft.CrossAxisAlignment.STRETCH

        role = user["role"]
        first = user["full_name"].split()[0]
        current = {"tab": None}
        flash = {}                # one-time message shown after a screen rebuild
        ui_state = {"collapsed": False}
        side, top = ft.Container(), ft.Container()
        body = ft.Container(expand=True, padding=24)
        scrim = ft.Container(expand=True, bgcolor="#000000", opacity=0.55, visible=False)
        layer = ft.Container(expand=True, visible=False)

        def compact():
            return ui_state["collapsed"] or width() < 980

        def content_width():
            return max(320, width() - (76 if compact() else 250) - 48)

        def half():
            cw = content_width()
            return cw if cw < 760 else (cw - 16) / 2

        def new_slot():
            s = ft.Column(spacing=0)
            if "msg" in flash:
                s.controls = [notice_box(flash.pop("msg"))]
            return s

        # ---- confirmation dialog (in-app modal) ----
        chat_open = {"j": None, "box": None}     # the chat that is on screen, if any
        toast = ft.Container(visible=False, right=20, top=84, bgcolor=NAVY, border_radius=12, padding=14,
                            border=make_border(GOLD))
        toast_state = {"until": 0.0}

        def show_toast(text):
            toast.content = ft.Row([ft.Icon(I("NOTIFICATIONS_ACTIVE"), color=GOLD, size=20),
                                    ft.Container(content=T(text, 13, True, WHITE), width=240)], spacing=10)
            toast.visible = True
            toast_state["until"] = time.time() + 7

        def close_modal(e=None):
            chat_open["j"] = None
            scrim.visible = False
            layer.visible = False
            page.update()

        def ask(title, text, yes_label, on_yes, icon="WARNING_AMBER"):
            def do_yes(e=None):
                close_modal()
                on_yes()
            dlg = card(ft.Column([
                ft.Row([icon_circle(icon, GOLD, NAVY_FIXED, 44), T(title, 18, True)], spacing=12),
                T(text, 14, color=MUTED),
                ft.Row([button("Cancel", close_modal, "soft", width=110),
                        button(yes_label, do_yes, "navy", width=150)], alignment=END, spacing=10),
            ], spacing=16), padding=24, width=440)
            layer.content = ft.Column([dlg], alignment=CENTER, horizontal_alignment=VCENTER, expand=True)
            scrim.visible = True
            layer.visible = True
            page.update()

        # ---- chat (one conversation per job) ----
        def chat_modal(j, draft=""):
            try:
                msgs = db.messages_for_job(con, user["id"], j["id"])
            except ValueError:
                return
            db.mark_chat_read(con, user["id"], j["id"])          # opening the chat clears its notification
            other = j["freelancer_name"] if role == "client" else j["client_name"]
            other_uid = j["freelancer_user_id"] if role == "client" else j["client_id"]
            note = ft.Column(spacing=0)
            box = field("Type a message", None, expand=True, value=draft)
            chat_open["j"], chat_open["box"] = j, box

            def bubble(m):
                mine = m["sender_id"] == user["id"]
                inner = ft.Container(content=ft.Column([
                    T(m["body"], 13, color=WHITE if mine else TEXT),
                    T(m["created_at"][5:16], 10, color=SIDE if mine else MUTED)], spacing=2),
                    bgcolor=PRIMARY if mine else SURFACE2, border_radius=12, padding=10,
                    width=280 if len(m["body"]) > 32 else None)
                return ft.Row([inner], alignment=END if mine else START)

            history = ft.Column([bubble(m) for m in msgs] or
                                [T("No messages yet. Say hello!", 13, color=MUTED)],
                                spacing=8, scroll=ft.ScrollMode.AUTO, height=300)

            def send(e=None):
                try:
                    db.send_message(con, user["id"], j["id"], box.value or "")
                except ValueError as err:
                    return say(note, str(err))
                chat_modal(j)

            box.on_submit = send
            dlg = card(ft.Column([
                ft.Row([avatar(other, 36, other_uid),
                        ft.Column([T("Chat with " + other, 16, True),
                                   T(f"{j['skill'].title()}  ·  ₱{j['budget']:.0f}", 11, color=MUTED)],
                                  spacing=0, expand=True),
                        icon_button("CLOSE", close_modal, "Close")], spacing=10),
                history, note,
                ft.Row([box, button("Send", send, "primary", 100, "SEND", 12)], spacing=8),
                T("New replies appear here automatically.", 11, color=MUTED)], spacing=12),
                padding=20, width=460)
            layer.content = ft.Column([dlg], alignment=CENTER, horizontal_alignment=VCENTER, expand=True)
            scrim.visible = True
            layer.visible = True
            page.update()

        # ---- payment (recorded in SkillLink; money moves through the method the client picks) ----
        def pay_modal(j):
            accounts = db.payout_for_job(con, user["id"], j["id"])
            avail = list(db.PAY_METHODS)
            first = next((x for x in avail if x in accounts), avail[0])
            method = dropdown("Payment method", [Opt(x) for x in avail], first, 400)
            ref = field("Reference number (not needed for cash)", 400)
            note = ft.Column(spacing=0)
            details = ft.Column(spacing=2)

            def show_details(e=None):
                a = accounts.get(method.value)
                if method.value == "Cash":
                    details.controls = [T("Pay in cash directly to the freelancer.", 12, color=MUTED)]
                elif a:
                    lines = [T("Send the money to:", 12, color=MUTED), T(a["account_name"], 15, True),
                             T(a["account_number"], 16, True, PRIMARY)]
                    if a["bank_name"]:
                        lines.insert(2, T(a["bank_name"], 13))
                    details.controls = lines
                else:
                    details.controls = [T(f"{j['freelancer_name']} has not added {method.value} details yet. "
                                          "Ask in the chat where to send the money.", 12, color=MUTED)]
                if e is not None:
                    page.update()

            method.on_select = show_details if hasattr(method, "on_select") else None
            try:
                method.on_change = show_details
            except Exception:
                pass
            show_details()
            no_acc = []

            def confirm(e=None):
                try:
                    db.pay_job(con, user["id"], j["id"], method.value, ref.value or "")
                except ValueError as err:
                    return say(note, str(err))
                close_modal()
                flash["msg"] = f"Payment of ₱{j['budget']:.0f} to {j['freelancer_name']} was recorded."
                switch("My Jobs")

            dlg = card(ft.Column([
                ft.Row([icon_circle("PAYMENTS_OUTLINED", GOLD, NAVY_FIXED, 44), T("Pay " + j["freelancer_name"], 18, True)],
                       spacing=12),
                T(f"Amount: ₱{j['budget']:.0f}  ·  {j['skill'].title()}", 15, True),
                T("Choose a method, send the money to the account shown, then enter the reference number "
                  "so SkillLink can record that this job is paid.", 12, color=MUTED),
                method, ft.Container(content=details, bgcolor=SURFACE2, border_radius=10, padding=12, width=400),
                *no_acc, ref, note,
                ft.Row([button("Cancel", close_modal, "soft", width=110),
                        button("Confirm payment", confirm, "gold", width=190, icon="CHECK")],
                       alignment=END, spacing=10)], spacing=14), padding=24, width=440)
            layer.content = ft.Column([dlg], alignment=CENTER, horizontal_alignment=VCENTER, expand=True)
            scrim.visible = True
            layer.visible = True
            page.update()

        def pay_pill(j):
            if j["paid"] and j["pay_confirmed"]:
                return pill(f"Paid · {j['pay_method']}", NAVY, WHITE)
            if j["paid"]:
                return pill(f"Payment sent · {j['pay_method']}", GOLD, NAVY_FIXED)
            return pill("Unpaid", BORDER, MUTED)

        # ---- delivered work: locked for the client until the payment is confirmed ----
        def human_size(n):
            return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"

        def files_box(j, role):
            files = db.list_deliveries(con, user["id"], j["id"])
            slot = new_slot()
            unlocked = bool(j["paid"] and j["pay_confirmed"])

            async def upload(e=None):
                try:
                    picked = await get_picker().pick_files(allow_multiple=False, with_data=True)
                except Exception as err:
                    return say(slot, f"Could not open the file picker: {err}")
                if not picked:
                    return
                f = picked[0]
                data = getattr(f, "bytes", None)
                if not data and getattr(f, "path", None):
                    try:
                        with open(f.path, "rb") as fh:
                            data = fh.read()
                    except OSError:
                        data = None
                try:
                    db.add_delivery(con, user["id"], j["id"], f.name, data or b"")
                except ValueError as err:
                    return say(slot, str(err))
                flash["msg"] = "Work uploaded. The client can download it after paying."
                switch(current["tab"])

            def remove(i):
                try:
                    db.delete_delivery(con, user["id"], i)
                except ValueError as err:
                    return say(slot, str(err))
                switch(current["tab"])

            async def download(i):
                try:
                    name, data = db.get_delivery(con, user["id"], i)
                except ValueError as err:
                    return say(slot, str(err))
                try:
                    saved = await get_picker().save_file(file_name=name, src_bytes=data)
                    if saved:                                  # desktop window: write the file where the user chose
                        with open(saved, "wb") as fh:
                            fh.write(data)
                except Exception as err:
                    return say(slot, f"Could not save the file: {err}")
                say(slot, "Download started.", True)

            def locked_click(e=None):
                if not j["paid"]:
                    say(slot, "You can't download this yet because you haven't paid. Pay for the job first.")
                else:
                    say(slot, "Your payment was sent. The download opens once the freelancer confirms it.")

            rows = []
            for d in files:
                info = ft.Column([T(d["filename"], 13, True), T(human_size(d["size"]), 11, color=MUTED)],
                                 spacing=0, expand=True)
                if role == "freelancer":
                    acts = [button("Download", lambda e, i=d["id"]: page.run_task(download, i), "soft", 120,
                                   "DOWNLOAD", 10)]
                    if not j["paid"]:
                        acts.append(button("Remove", lambda e, i=d["id"]: remove(i), "soft", 110,
                                           "DELETE_OUTLINE", 10))
                elif unlocked:
                    acts = [button("Download", lambda e, i=d["id"]: page.run_task(download, i), "gold", 130,
                                   "DOWNLOAD", 10)]
                else:
                    acts = [pill("Locked", BORDER, MUTED),
                            button("Download", locked_click, "soft", 130, "LOCK_OUTLINE", 10)]
                rows.append(ft.Container(content=ft.Row([ft.Icon(ft.Icons.INSERT_DRIVE_FILE_OUTLINED, color=MUTED), info]
                                                        + acts, spacing=10, vertical_alignment=VCENTER),
                                         padding=8, border_radius=10, bgcolor=FIELD))
            if role == "freelancer":
                title = "Your finished work"
                hint = "The client can download it only after paying and after you confirm the payment."
            else:
                title = "Delivered work"
                if not files:
                    hint = "The freelancer has not uploaded the work yet."
                elif unlocked:
                    hint = "Payment confirmed. You can download your files."
                elif j["paid"]:
                    hint = "Waiting for the freelancer to confirm your payment."
                else:
                    hint = "Pay for this job to unlock the download."
            body = [T(title, 13, True), T(hint, 11, color=MUTED)] + rows
            if role == "freelancer":
                body.append(button("Upload work", upload, "primary", 150, "UPLOAD_FILE", 8))
            body.append(slot)
            return ft.Container(content=ft.Column(body, spacing=6), bgcolor=SURFACE2, border_radius=10, padding=12)

        # ---- profile photo (clients and freelancers) ----
        def photo_card():
            slot = new_slot()
            has = db.get_photo(con, user["id"]) is not None

            async def choose(e=None):
                try:
                    files = await get_picker().pick_files(allow_multiple=False, with_data=True,
                                                          file_type=ft.FilePickerFileType.IMAGE)
                except Exception as err:
                    return say(slot, f"Could not open the file picker: {err}")
                if not files:
                    return
                f = files[0]
                data = getattr(f, "bytes", None)
                if not data and getattr(f, "path", None):          # desktop window: read the chosen file
                    try:
                        with open(f.path, "rb") as fh:
                            data = fh.read()
                    except OSError:
                        data = None
                try:
                    db.set_photo(con, user["id"], data or b"")
                except ValueError as err:
                    return say(slot, str(err))
                flash["msg"] = "Profile photo updated."
                switch(current["tab"])

            def remove(e=None):
                db.remove_photo(con, user["id"])
                flash["msg"] = "Profile photo removed."
                switch(current["tab"])

            return card(ft.Column([
                T("Profile photo", 16, True),
                ft.Row([avatar(user["full_name"], 96, user["id"]),
                        ft.Column([T(user["full_name"], 15, True),
                                   T("Clients and freelancers see this photo on your profile, in chats and in search results.",
                                     12, color=MUTED),
                                   ft.Row([button("Upload photo" if not has else "Change photo", choose, "primary", 170,
                                                  "PHOTO_CAMERA_OUTLINED", 10)] +
                                          ([button("Remove", remove, "soft", 110, "DELETE_OUTLINE", 10)] if has else []),
                                          spacing=10, wrap=True)],
                                  spacing=8, expand=True)], spacing=20),
                T("JPG, PNG, GIF or WebP. It is cropped to a square.", 11, color=MUTED), slot], spacing=12))

        # ---- shared rows ----
        def activity_row(j, perspective):
            who = j["freelancer_name"] if perspective == "client" else j["client_name"]
            who_uid = j["freelancer_user_id"] if perspective == "client" else j["client_id"]
            return ft.Container(content=ft.Row([
                avatar(who, 38, who_uid),
                ft.Column([T(who, 14, True),
                           T(f"{j['skill'].title()}  ·  ₱{j['budget']:.0f}  ·  {j['created_at'][:10]}",
                             12, color=MUTED)], spacing=1, expand=True),
                status_badge(j)], spacing=12), padding=10, border_radius=10, bgcolor=FIELD)

        def hero(title, text, actions, icon):
            return ft.Container(content=ft.Row([
                ft.Column([T(title, 24, True, WHITE), T(text, 14, color=SIDE),
                           ft.Container(height=4), ft.Row(actions, wrap=True, spacing=10, run_spacing=10)],
                          spacing=6, expand=True),
                *([icon_circle(icon, GOLD, NAVY_FIXED, 84)] if content_width() > 640 else [])], spacing=20),
                bgcolor=NAVY, border_radius=16, padding=28)

        # ============================ CLIENT ============================
        def client_home():
            jobs = db.jobs_for_client(con, user["id"])
            n = lambda s: sum(1 for j in jobs if j["status"] == s)
            waiting = db.alert_count(con, user)
            listings = db.all_listings(con)
            ranked = browse(listings, build_skill_table(listings))     # max-heap, best rated first
            seen, picks = set(), []
            for f in ranked:
                if f["id"] not in seen:
                    seen.add(f["id"])
                    picks.append(f)
                if len(picks) == 3:
                    break
            items = [
                hero(f"Welcome back, {first}",
                     "Find skilled NEMSU freelancers, compare matches and manage your projects in one place.",
                     [button("Find Talent", lambda e: switch("Find Talent"), "gold", 150, "SEARCH"),
                      button("Browse freelancers", lambda e: switch("Browse"), "soft", 200, "PEOPLE_OUTLINE")],
                     "WORK_OUTLINE"),
                grid([stat_tile("WORK_OUTLINE", "Total requests", len(jobs)),
                      stat_tile("HOURGLASS_EMPTY", "Pending", n("pending")),
                      stat_tile("PLAY_CIRCLE_OUTLINE", "In progress", n("accepted")),
                      stat_tile("CHECK_CIRCLE_OUTLINE", "Completed", n("done"))]),
            ]
            if waiting:
                items.append(card(ft.Row([icon_circle("STAR", GOLD, NAVY_FIXED, 40),
                                          ft.Column([T(f"{waiting} completed job(s) waiting for your rating", 14, True),
                                                     T("Your rating helps other clients choose well.", 12, color=MUTED)],
                                                    spacing=1, expand=True),
                                          button("Rate now", lambda e: switch("My Jobs"), "gold", 120)], spacing=14),
                                  bg=SURFACE2))
            recent = card(ft.Column([section_title("Recent activity",
                                                   link("View all", lambda e: switch("My Jobs")))] +
                                    ([activity_row(j, "client") for j in jobs[:5]] or
                                     [T("No activity yet. Hire your first freelancer!", 13, color=MUTED)]),
                                    spacing=10), width=half())
            toprated = card(ft.Column([section_title("Top-rated freelancers",
                                                     link("Browse all", lambda e: switch("Browse")))] +
                                      [ft.Container(content=ft.Row([
                                          avatar(f["name"], 38, f["user_id"]),
                                          ft.Column([T(f["name"], 14, True),
                                                     T(f["skill"].title(), 12, color=MUTED)], spacing=1, expand=True),
                                          rating_line(f["rating"], None, 14)], spacing=12),
                                          padding=10, border_radius=10, bgcolor=FIELD) for f in picks] or
                                      [T("No freelancers yet.", 13, color=MUTED)], spacing=10), width=half())
            items.append(grid([recent, toprated]))
            return ft.Column(items, spacing=20)

        def find_view():
            sel = {"skill": db.SKILLS[0]}
            chips = ft.Row(wrap=True, spacing=8, run_spacing=8)
            budget = field("Budget (PHP)", 220, prefix_icon=I("PAYMENTS_OUTLINED"))
            desc = field("What do you need? (short)", 360, prefix_icon=I("EDIT_NOTE"))
            slot = new_slot()
            results = ft.Column(spacing=14)
            last = {}

            def draw_chips():
                chips.controls = [chip_btn(s.title(), s == sel["skill"], lambda e, s=s: pick(s))
                                  for s in db.SKILLS]

            def pick(s):
                sel["skill"] = s
                draw_chips()
                page.update()

            draw_chips()

            def hire(f):
                try:
                    db.create_job(con, user["id"], f["id"], last["skill"], last["budget"], last["desc"])
                except ValueError as err:
                    return say(slot, str(err))
                say(slot, f"Request sent to {f['name']}. Track it in My Jobs.", True)

            def result_card(rank, score, f):
                diff = f["price"] - last["budget"]
                fit = "Within budget" if diff <= 0 else f"₱{diff:.0f} over budget"
                info = [ft.Row([pill("BEST MATCH" if rank == 1 else f"#{rank}",
                                     GOLD if rank == 1 else SURFACE2, NAVY_FIXED if rank == 1 else MUTED),
                                T(f["name"], 17, True)], spacing=8),
                        T(f["skill"].title(), 12, color=MUTED), rating_line(f["rating"], f["rating_count"])]
                if f["bio"]:
                    info.append(T(f["bio"][:100], 12, color=MUTED))
                if f["portfolio_url"]:
                    info.append(link(f["portfolio_url"], lambda e: None, 12))
                right = ft.Column([T(f"₱{f['price']:.0f}", 18, True), T(fit, 11, color=MUTED), score_bar(score),
                                   button("Hire", lambda e, f=f: hire(f), "primary", 140, "HANDSHAKE", 10)],
                                  spacing=6, horizontal_alignment=ft.CrossAxisAlignment.END)
                return card(ft.Row([score_badge(score), ft.Column(info, spacing=3, expand=True), right],
                                   spacing=16, vertical_alignment=VCENTER))

            def find(e=None):
                try:
                    b = float(budget.value)
                    if b <= 0:
                        raise ValueError
                except (ValueError, TypeError):
                    return say(slot, "Enter a budget greater than 0.")
                last.update(skill=sel["skill"], budget=b, desc=desc.value or "")
                slot.controls = []
                table_ = build_skill_table(db.all_listings(con))            # hash table
                top_ = find_top_matches(table_, sel["skill"], b, k=3)       # max-heap, top 3
                results.controls = [T(f"Top matches for {sel['skill'].title()}  ·  budget ₱{b:.0f}", 16, True)]
                if not top_:
                    results.controls = [empty_state("SEARCH", "No freelancers offer this skill yet",
                                                    "Try another skill or check back soon.")]
                for rank, (score, f) in enumerate(top_, 1):
                    results.controls.append(result_card(rank, score, f))
                page.update()

            form = card(ft.Column([
                T("Find Talent", 20, True),
                T("Choose a skill, set your budget, and SkillLink ranks the best matches by rating and price fit.",
                  13, color=MUTED),
                T("Skill needed", 13, True), chips,
                ft.Row([budget, desc], wrap=True, spacing=12, run_spacing=12), slot,
                button("Find top 3 matches", find, "primary", 220, "AUTO_AWESOME", 14),
                T("Match score = 60% rating + 40% price fit", 12, color=MUTED)], spacing=14))
            if not results.controls:
                results.controls = [empty_state("SEARCH", "Your best matches will appear here",
                                                "Pick a skill and a budget above to get started.")]
            return ft.Column([form, results], spacing=20)

        def browse_view():
            q = field("Search by name", 220, prefix_icon=I("SEARCH"))
            sk = dropdown("Skill", [Opt(key="all", text="All skills")] + skill_options(), "all", 220)
            mp = field("Max price (PHP)", 160)
            mr = dropdown("Minimum rating", [Opt(key="0", text="Any rating"), Opt(key="3", text="3.0 and up"),
                                             Opt(key="4", text="4.0 and up"), Opt(key="4.5", text="4.5 and up")],
                          "0", 180)
            slot = new_slot()
            count = T("", 13, color=MUTED)
            cards = ft.Row(wrap=True, spacing=16, run_spacing=16)

            def hire(f):
                try:
                    db.create_job(con, user["id"], f["id"], f["skill"], f["price"], "")
                except ValueError as err:
                    return say(slot, str(err))
                say(slot, f"Request sent to {f['name']} (budget ₱{f['price']:.0f}). Track it in My Jobs.", True)

            def listing_card(f):
                info = [T(f["name"], 16, True),
                        ft.Row([pill(f["skill"].title(), SURFACE2, LINK),
                                T(f"₱{f['price']:.0f}", 14, True)], spacing=8),
                        rating_line(f["rating"], f["rating_count"])]
                info.append(T(f["bio"][:90] if f["bio"] else "No bio yet.", 12, color=MUTED))
                if f["portfolio_url"]:
                    info.append(link(f["portfolio_url"], lambda e: None, 12))
                return card(ft.Column([ft.Row([avatar(f["name"], 52, f["user_id"]), ft.Column(info, spacing=4, expand=True)],
                                              spacing=14, vertical_alignment=ft.CrossAxisAlignment.START),
                                       button("Hire", lambda e, f=f: hire(f), "primary", None, "HANDSHAKE", 10)],
                                      spacing=14), width=340)

            def apply(e=None, refresh=True):
                try:
                    maxp = float(mp.value) if (mp.value or "").strip() else None
                except ValueError:
                    return say(slot, "Max price must be a number.")
                listings = db.all_listings(con)
                table_ = build_skill_table(listings)                         # hash table
                skill = None if sk.value in (None, "all") else sk.value
                found = browse(listings, table_, q.value or "", skill, maxp, float(mr.value or 0))
                count.value = f"{len(found)} freelancer listing(s), best rated first"
                cards.controls = [listing_card(f) for f in found[:30]] or \
                                 [empty_state("PEOPLE_OUTLINE", "No freelancers match", "Try loosening your filters.")]
                if refresh:
                    page.update()

            apply(refresh=False)
            bar = card(ft.Column([ft.Row([q, sk, mp, mr], wrap=True, spacing=12, run_spacing=12),
                                  button("Apply filters", apply, "primary", 160, "FILTER_LIST", 12)], spacing=14))
            return ft.Column([slot, bar, count, cards], spacing=16)

        def client_jobs_view():
            flt = {"v": "All"}
            labels = {"All": None, "Pending": "pending", "Accepted": "accepted",
                      "Completed": "done", "Declined": "declined"}
            slot = new_slot()
            chips = ft.Row(wrap=True, spacing=8, run_spacing=8)
            col = ft.Column(spacing=14)
            jobs = db.jobs_for_client(con, user["id"])
            unread = db.unread_by_job(con, user["id"])

            def rate_box(j):
                state = {"v": 0}
                row = ft.Row(spacing=2)
                note = ft.Column(spacing=0)
                review = field("Write a short review (optional)", 420, multiline=True, min_lines=2, max_lines=3,
                               max_length=300)

                def draw():
                    row.controls = [ft.Container(content=ft.Icon(ft.Icons.STAR if i <= state["v"] else
                                                                 ft.Icons.STAR_BORDER, color=GOLD, size=30),
                                                 on_click=lambda e, i=i: setv(i)) for i in range(1, 6)]

                def setv(i):
                    state["v"] = i
                    draw()
                    page.update()

                def submit(e=None):
                    if not state["v"]:
                        return say(note, "Tap the stars to choose a rating.")
                    try:
                        db.rate_job(con, user["id"], j["id"], state["v"], review.value or "")
                    except ValueError as err:
                        return say(note, str(err))
                    flash["msg"] = f"Thanks! You rated {j['freelancer_name']} {state['v']}/5."
                    switch("My Jobs")

                draw()
                return ft.Container(content=ft.Column([
                    T("This job is complete. How was the work?", 13, True), row, review, note,
                    button("Submit rating", submit, "gold", 150, "STAR", 10)], spacing=8),
                    bgcolor=SURFACE2, border_radius=10, padding=14)

            def job_card(j):
                parts = [ft.Row([avatar(j["freelancer_name"], 44, j["freelancer_user_id"]),
                                 ft.Column([T(j["freelancer_name"], 16, True),
                                            T(f"{j['skill'].title()}  ·  ₱{j['budget']:.0f}  ·  {j['created_at'][:10]}",
                                              12, color=MUTED)], spacing=2, expand=True),
                                 status_badge(j)], spacing=12)]
                if j["description"]:
                    parts.append(T(j["description"], 13))
                s = j["status"]
                if s == "pending":
                    parts.append(T("Waiting for the freelancer to accept your request.", 12, color=MUTED))
                elif s == "declined":
                    parts.append(T("The freelancer declined. Try another match.", 12, color=MUTED))
                elif s == "accepted":
                    parts.append(T("In progress. You can rate once the freelancer marks it complete.", 12, color=MUTED))
                elif not j["rating"]:
                    parts.append(rate_box(j))
                else:
                    parts.append(ft.Row([stars(j["rating"], 18), T("Your rating", 12, color=MUTED)], spacing=8))
                    if j["review"]:
                        parts.append(T("“" + j["review"] + "”", 13, color=MUTED, italic=True))
                actions = []
                if s != "declined":
                    n_new = unread.get(j["id"], 0)
                    actions.append(button(f"Chat ({n_new} new)" if n_new else "Chat", lambda e, j=j: chat_modal(j),
                                          "gold" if n_new else "soft", 150 if n_new else 110,
                                          "CHAT_BUBBLE_OUTLINE", 10))
                if s in ("accepted", "done"):
                    actions.append(pay_pill(j) if j["paid"] else
                                   button("Pay", lambda e, j=j: pay_modal(j), "gold", 110, "PAYMENTS_OUTLINED", 10))
                if actions:
                    parts.append(ft.Row(actions, spacing=10, vertical_alignment=VCENTER))
                if s in ("accepted", "done"):
                    parts.append(files_box(j, "client"))
                return card(ft.Column(parts, spacing=12))

            def draw():
                chips.controls = [chip_btn(k, flt["v"] == k, lambda e, k=k: set_filter(k)) for k in labels]
                want = labels[flt["v"]]
                shown = [j for j in jobs if want is None or j["status"] == want]
                col.controls = [job_card(j) for j in shown] or \
                               [empty_state("WORK_OUTLINE", "No jobs here yet",
                                            "Use Find Talent or Browse to hire a freelancer.")]

            def set_filter(k):
                flt["v"] = k
                draw()
                page.update()

            draw()
            return ft.Column([slot, chips, col], spacing=16)

        # ============================ FREELANCER ============================
        def freelancer_home():
            prof = db.get_freelancer(con, user["id"])
            jobs = db.jobs_for_freelancer(con, user["id"])
            n = lambda s: sum(1 for j in jobs if j["status"] == s)
            items = [
                hero(f"Welcome back, {first}",
                     "Manage your requests, keep your profile sharp and build a rating clients trust.",
                     [button("Job requests", lambda e: switch("Job Requests"), "gold", 160, "ASSIGNMENT_OUTLINED"),
                      button("Edit profile", lambda e: switch("My Profile"), "soft", 150, "EDIT")], "WORK_OUTLINE"),
                grid([stat_tile("STAR_OUTLINE", "Average rating", f"{prof['rating']:.2f}" if prof else "-"),
                      stat_tile("HOURGLASS_EMPTY", "Pending requests", n("pending")),
                      stat_tile("PLAY_CIRCLE_OUTLINE", "Active jobs", n("accepted")),
                      stat_tile("CHECK_CIRCLE_OUTLINE", "Completed jobs", n("done"))]),
            ]
            if not prof:
                items.append(card(ft.Row([icon_circle("PERSON_OUTLINE", GOLD, NAVY_FIXED, 40),
                                          ft.Column([T("Complete your profile to get found", 14, True),
                                                     T("Clients can only hire you after you list a skill and a price.",
                                                       12, color=MUTED)], spacing=1, expand=True),
                                          button("Set up profile", lambda e: switch("My Profile"), "gold", 150)],
                                         spacing=14), bg=SURFACE2))
            new_msgs = sum(db.unread_by_job(con, user["id"]).values())
            if new_msgs:
                items.insert(1, card(ft.Row([icon_circle("CHAT_BUBBLE_OUTLINE", GOLD, NAVY_FIXED, 40),
                                             ft.Column([T(f"{new_msgs} unread message(s)", 14, True),
                                                        T("Open Job Requests and tap Chat to reply.", 12, color=MUTED)],
                                                       spacing=1, expand=True),
                                             button("Open", lambda e: switch("Job Requests"), "gold", 110)],
                                            spacing=14), bg=SURFACE2))
            items.append(card(ft.Column([section_title("Recent requests",
                                                       link("View all", lambda e: switch("Job Requests")))] +
                                        ([activity_row(j, "freelancer") for j in jobs[:5]] or
                                         [T("No requests yet. They will appear here.", 13, color=MUTED)]),
                                        spacing=10)))
            return ft.Column(items, spacing=20)

        def payout_card():
            saved = db.my_payouts(con, user["id"])
            pslot = new_slot()
            pm = dropdown("Method", [Opt(x) for x in db.ACCOUNT_METHODS], db.ACCOUNT_METHODS[0], 200)
            pname = field("Account name", 260, max_length=60)
            pnum = field("Account number", 260, max_length=30)
            pbank = field("Bank name", 260, max_length=40)

            def sync(e=None):
                a = saved.get(pm.value)
                pname.value = a["account_name"] if a else user["full_name"]
                pnum.value = a["account_number"] if a else ""
                pbank.value = a["bank_name"] if a else ""
                pbank.visible = pm.value == "Bank transfer"
                if e is not None:
                    page.update()

            def save_pay(e=None):
                try:
                    db.set_payout(con, user["id"], pm.value, pname.value, pnum.value, pbank.value)
                except ValueError as err:
                    return say(pslot, str(err))
                flash["msg"] = f"{pm.value} details saved."
                switch("My Profile")

            def drop(e=None, m=""):
                db.remove_payout(con, user["id"], m)
                flash["msg"] = f"{m} details removed."
                switch("My Profile")

            pm.on_change = sync
            try:
                pm.on_select = sync
            except Exception:
                pass
            sync()
            rows = [ft.Container(content=ft.Row([
                ft.Column([T(m, 13, True), T(a["account_name"] + "  ·  " + a["account_number"] +
                                              (("  ·  " + a["bank_name"]) if a["bank_name"] else ""), 12, color=MUTED)],
                          spacing=0, expand=True),
                button("Remove", lambda e, m=m: drop(e, m), "soft", 110, "DELETE_OUTLINE", 10)], spacing=10),
                padding=10, border_radius=10, bgcolor=FIELD) for m, a in saved.items()]
            return card(ft.Column([
                T("Where do you want to be paid?", 16, True),
                T("Clients see these details only after you accept their job, so they know where to send the "
                  "money. They are never shown in search results or on your public profile.", 12, color=MUTED),
                *(rows or [T("No payment details yet. Add at least one so clients can pay you.", 12, color=MUTED)]),
                ft.Row([pm, pname], spacing=12, wrap=True), ft.Row([pnum, pbank], spacing=12, wrap=True), pslot,
                button("Save payment details", save_pay, "primary", 240, "SAVE", 13)], spacing=12))

        def profile_view():
            prof = db.get_freelancer(con, user["id"])
            jobs = db.jobs_for_freelancer(con, user["id"])
            have = {s["skill"]: s["price"] for s in prof["skills"]} if prof else {}
            slot = new_slot()
            bio = field("Professional bio (max 200 characters)", 460, value=prof["bio"] if prof else "",
                        multiline=True, min_lines=2, max_lines=4)
            url = field("Portfolio link (optional)", 460, value=prof["portfolio_url"] if prof else "",
                        prefix_icon=I("LINK"))
            boxes = {}
            for s in db.SKILLS:
                cb = ft.Checkbox(label=s.title(), value=s in have, active_color=PRIMARY)
                pr = field("Price (PHP)", 140, value=str(int(have[s])) if s in have else "")
                boxes[s] = (cb, pr)

            def save(e=None):
                chosen = {s: pr.value for s, (cb, pr) in boxes.items() if cb.value}
                try:
                    db.save_profile(con, user["id"], bio.value, url.value, chosen)
                except ValueError as err:
                    return say(slot, str(err))
                flash["msg"] = "Profile saved."
                switch("My Profile")

            if prof:
                headline = ft.Container(content=ft.Row([
                    avatar(user["full_name"], 84, user["id"]),
                    ft.Column([T(user["full_name"], 22, True, WHITE),
                               T("NEMSU Freelancer", 13, True, GOLD),
                               ft.Row([stars(prof["rating"], 18),
                                       T(f"{prof['rating']:.2f}  ·  {prof['rating_count']} rating(s)", 13, color=SIDE)],
                                      spacing=8),
                               T(prof["bio"] or "Add a short bio so clients get to know you.", 13, color=SIDE),
                               *([link(prof["portfolio_url"], lambda e: None)] if prof["portfolio_url"] else [])],
                              spacing=4, expand=True)], spacing=20),
                    bgcolor=NAVY, border_radius=16, padding=26)
                skills = card(ft.Column([T("Skills and services", 16, True),
                                         grid([ft.Container(content=ft.Row([
                                             T(s["skill"].title(), 13, True), pill(f"₱{s['price']:.0f}", GOLD, NAVY_FIXED)],
                                             spacing=10), bgcolor=SURFACE2, border_radius=10, padding=12)
                                             for s in prof["skills"]], 10)], spacing=12))
                rated = [j for j in jobs if j["rating"]]
                reviews = card(ft.Column([T("Client ratings and reviews", 16, True)] + (
                    [ft.Container(content=ft.Column([ft.Row([avatar(j["client_name"], 34, j["client_id"]),
                                                  ft.Column([T(j["client_name"], 13, True),
                                                             T(f"{j['skill'].title()}  ·  {j['created_at'][:10]}",
                                                               11, color=MUTED)], spacing=0, expand=True),
                                                  stars(j["rating"], 16)], spacing=12),
                                                  *([T("“" + j["review"] + "”", 13, color=MUTED, italic=True)]
                                                    if j["review"] else [])], spacing=8),
                                  padding=10, border_radius=10, bgcolor=FIELD) for j in rated]
                    or [T("No ratings yet. Complete jobs to earn your first one.", 13, color=MUTED)]), spacing=10))
                top_parts = [headline, skills, reviews]
            else:
                top_parts = [empty_state("PERSON_OUTLINE", "You are not listed yet",
                                         "Fill in the form below and save to appear in client searches.")]
            form = card(ft.Column([T("Edit profile", 16, True), bio, url,
                                   T("Skills you offer (tick a skill and set a price)", 13, color=MUTED),
                                   *[ft.Row([ft.Container(content=cb, width=250), pr], spacing=12)
                                     for cb, pr in boxes.values()],
                                   button("Save profile", save, "primary", 200, "SAVE", 13)], spacing=12))
            return ft.Column([slot] + top_parts + [photo_card(), payout_card(), form], spacing=20)

        def client_profile_view():
            acc = db.get_account(con, user["id"])
            jobs = db.jobs_for_client(con, user["id"])
            slot = new_slot()
            name = field("Your name or organization", 460, value=acc["full_name"], max_length=60)
            about = field("About you (what you or your organization does)", 460, value=acc["about"],
                          multiline=True, min_lines=2, max_lines=4, max_length=200)

            def save(e=None):
                try:
                    db.update_account(con, user["id"], name.value, about.value)
                except ValueError as err:
                    return say(slot, str(err))
                user["full_name"] = (name.value or "").strip()[:60]
                flash["msg"] = "Profile saved."
                switch("My Profile")

            done = len([j for j in jobs if j["status"] == "done"])
            headline = ft.Container(content=ft.Row([
                avatar(user["full_name"], 84, user["id"]),
                ft.Column([T(user["full_name"], 22, True, WHITE),
                           T("NEMSU Client", 13, True, GOLD),
                           T(acc["about"] or "Add a short description so freelancers know who they are working with.",
                             13, color=SIDE),
                           T(f"{len(jobs)} request(s)  ·  {done} completed", 12, color=SIDE)],
                          spacing=4, expand=True)], spacing=20),
                bgcolor=NAVY, border_radius=16, padding=26)
            form = card(ft.Column([T("Edit profile", 16, True), name, about,
                                   T(f"Username: {acc['username']}", 12, color=MUTED),
                                   button("Save profile", save, "primary", 200, "SAVE", 13)], spacing=12))
            return ft.Column([slot, headline, photo_card(), form], spacing=20)

        def freelancer_requests_view():
            flt = {"v": "All"}
            labels = {"All": None, "Pending": "pending", "Accepted": "accepted",
                      "Completed": "done", "Declined": "declined"}
            slot = new_slot()
            chips = ft.Row(wrap=True, spacing=8, run_spacing=8)
            col = ft.Column(spacing=14)
            jobs = db.jobs_for_freelancer(con, user["id"])
            unread = db.unread_by_job(con, user["id"])

            def act(job_id, new, msg):
                try:
                    db.update_job_status(con, user["id"], job_id, new)
                except ValueError:
                    pass
                flash["msg"] = msg
                switch("Job Requests")

            def confirm_pay(i):
                try:
                    db.confirm_payment(con, user["id"], i)
                except ValueError as err:
                    return say(slot, str(err))
                flash["msg"] = "Payment confirmed. The client can now download the work."
                switch("Job Requests")

            def job_card(j):
                parts = [ft.Row([avatar(j["client_name"], 44, j["client_id"]),
                                 ft.Column([T(j["client_name"], 16, True),
                                            T(f"{j['skill'].title()}  ·  Budget ₱{j['budget']:.0f}  ·  {j['created_at'][:10]}",
                                              12, color=MUTED)], spacing=2, expand=True),
                                 status_badge(j)], spacing=12)]
                if j["description"]:
                    parts.append(T(j["description"], 13))
                s = j["status"]
                if s == "pending":
                    parts.append(ft.Row([
                        button("Accept", lambda e, i=j["id"]: act(i, "accepted", "Request accepted."),
                               "primary", 130, "CHECK", 10),
                        button("Decline", lambda e, i=j["id"]: act(i, "declined", "Request declined."),
                               "soft", 130, "CLOSE", 10)], spacing=10))
                elif s == "accepted":
                    parts.append(button("Mark as completed",
                                        lambda e, i=j["id"]: act(i, "done", "Job marked as completed."),
                                        "gold", 200, "CHECK_CIRCLE_OUTLINE", 10))
                elif s == "done":
                    parts.append(ft.Row([stars(j["rating"], 18), T("Client rating", 12, color=MUTED)], spacing=8)
                                 if j["rating"] else T("Completed. Waiting for the client's rating.", 12, color=MUTED))
                    if j["review"]:
                        parts.append(T("“" + j["review"] + "”", 13, color=MUTED, italic=True))
                actions = []
                if s != "declined":
                    n_new = unread.get(j["id"], 0)
                    actions.append(button(f"Chat ({n_new} new)" if n_new else "Chat", lambda e, j=j: chat_modal(j),
                                          "gold" if n_new else "soft", 150 if n_new else 110,
                                          "CHAT_BUBBLE_OUTLINE", 10))
                if s in ("accepted", "done"):
                    actions.append(pay_pill(j) if j["paid"] else T("Waiting for the client's payment", 12, color=MUTED))
                    if j["paid"] and not j["pay_confirmed"]:
                        actions.append(button("Confirm payment received", lambda e, i=j["id"]: confirm_pay(i),
                                              "gold", 250, "CHECK_CIRCLE_OUTLINE", 10))
                if actions:
                    parts.append(ft.Row(actions, spacing=10, vertical_alignment=VCENTER))
                if s in ("accepted", "done"):
                    parts.append(files_box(j, "freelancer"))
                return card(ft.Column(parts, spacing=12))

            def draw():
                chips.controls = [chip_btn(k, flt["v"] == k, lambda e, k=k: set_filter(k)) for k in labels]
                want = labels[flt["v"]]
                shown = [j for j in jobs if want is None or j["status"] == want]
                col.controls = [job_card(j) for j in shown] or \
                               [empty_state("ASSIGNMENT_OUTLINED", "No requests here",
                                            "New requests from clients will show up here.")]

            def set_filter(k):
                flt["v"] = k
                draw()
                page.update()

            draw()
            return ft.Column([slot, chips, col], spacing=16)

        # ============================ ADMIN ============================
        def admin_home():
            st = db.stats(con)
            jobs = db.all_jobs(con)
            by_status = [("Pending", sum(1 for j in jobs if j["status"] == "pending")),
                         ("Accepted", sum(1 for j in jobs if j["status"] == "accepted")),
                         ("Completed", sum(1 for j in jobs if j["status"] == "done")),
                         ("Declined", sum(1 for j in jobs if j["status"] == "declined"))]
            by_skill = {}
            for j in jobs:
                by_skill[j["skill"].title()] = by_skill.get(j["skill"].title(), 0) + 1
            skills_data = sorted(by_skill.items(), key=lambda kv: -kv[1])[:5]
            icons = {"Users": "GROUPS", "Freelancers": "BRUSH", "Clients": "BUSINESS_CENTER",
                     "Jobs": "WORK_OUTLINE", "Completed": "CHECK_CIRCLE_OUTLINE",
                     "Paid": "PAYMENTS_OUTLINED"}
            return ft.Column([
                hero("Administration", "Monitor users, jobs and activity across the SkillLink platform.",
                     [button("Manage users", lambda e: switch("Users"), "gold", 160, "PEOPLE_OUTLINE"),
                      button("Manage jobs", lambda e: switch("Jobs"), "soft", 150, "WORK_OUTLINE")],
                     "ADMIN_PANEL_SETTINGS_OUTLINED"),
                grid([stat_tile(icons.get(k, "CIRCLE"), k if k != "Users" else "Total users", v, 210)
                      for k, v in st.items()]),
                grid([bar_chart("Jobs by status", by_status, half()),
                      bar_chart("Most requested skills", skills_data, half())]),
                card(ft.Column([section_title("Recent jobs", link("Manage", lambda e: switch("Jobs")))] +
                               ([ft.Container(content=ft.Row([
                                   ft.Column([T(f"{j['client_name']} to {j['freelancer_name']}", 14, True),
                                              T(f"{j['skill'].title()}  ·  ₱{j['budget']:.0f}  ·  {j['created_at'][:10]}",
                                                12, color=MUTED)], spacing=1, expand=True),
                                   status_badge(j)], spacing=12), padding=10, border_radius=10, bgcolor=FIELD)
                                 for j in jobs[:5]] or [T("No jobs yet.", 13, color=MUTED)]), spacing=10)),
            ], spacing=20)

        def admin_users_view():
            q = field("Search name, username or role", 380, prefix_icon=I("SEARCH"))
            slot = new_slot()
            holder = ft.Container()

            def do_reset(u):
                db.reset_password(con, u["id"])
                say(slot, f"Password for @{u['username']} was reset to 1234.", True)

            def do_delete(u):
                try:
                    db.delete_user(con, u["id"])
                except ValueError as err:
                    return say(slot, str(err))
                slot.controls = [notice_box(f"Deleted {u['full_name']} and all their jobs.")]
                draw()
                page.update()

            def draw():
                term = (q.value or "").strip().lower()
                rows = []
                for u in db.all_users(con):
                    if term and term not in f"{u['full_name']} {u['username']} {u['role']}".lower():
                        continue
                    if u["role"] == "admin":
                        actions = T("Protected", 12, color=MUTED)
                    else:
                        actions = ft.Row([
                            icon_button("LOCK_RESET", lambda e, u=u: ask(
                                "Reset password?", f"Set the password for @{u['username']} to 1234?",
                                "Reset password", lambda u=u: do_reset(u), "LOCK_RESET"), "Reset password"),
                            icon_button("DELETE_OUTLINE", lambda e, u=u: ask(
                                "Delete this user?",
                                f"This permanently removes {u['full_name']} and every job they are part of.",
                                "Delete user", lambda u=u: do_delete(u)), "Delete user")], spacing=8)
                    rows.append([ft.Row([avatar(u["full_name"], 30, u["id"]), T(u["full_name"], 13, True)], spacing=10),
                                 T("@" + u["username"], 13, color=MUTED),
                                 pill(u["role"].title(), NAVY if u["role"] == "admin" else SURFACE2,
                                      WHITE if u["role"] == "admin" else LINK), actions])
                holder.content = table(["Full name", "Username", "Role", "Actions"], [250, 170, 130, 140], rows) \
                    if rows else empty_state("PEOPLE_OUTLINE", "No users found", "Try a different search.")

            q.on_change = lambda e: (draw(), page.update())
            draw()
            return ft.Column([slot, card(ft.Column([q, holder], spacing=14))], spacing=16)

        def admin_jobs_view():
            flt = {"v": "All"}
            labels = {"All": None, "Pending": "pending", "Accepted": "accepted",
                      "Completed": "done", "Declined": "declined"}
            slot = new_slot()
            chips = ft.Row(wrap=True, spacing=8, run_spacing=8)
            holder = ft.Container()

            def do_delete(j):
                db.delete_job(con, j["id"])
                slot.controls = [notice_box("Job deleted.")]
                draw()
                page.update()

            def draw():
                chips.controls = [chip_btn(k, flt["v"] == k, lambda e, k=k: set_filter(k)) for k in labels]
                want = labels[flt["v"]]
                rows = []
                for j in db.all_jobs(con):
                    if want and j["status"] != want:
                        continue
                    rows.append([T(j["client_name"], 13, True), T(j["freelancer_name"], 13, True),
                                 T(j["skill"].title(), 13, color=MUTED), T(f"₱{j['budget']:.0f}", 13),
                                 status_badge(j),
                                 stars(j["rating"], 14) if j["rating"] else T("-", 13, color=MUTED),
                                 icon_button("DELETE_OUTLINE", lambda e, j=j: ask(
                                     "Delete this job?",
                                     f"Remove the {j['skill']} job between {j['client_name']} and "
                                     f"{j['freelancer_name']}? Any rating it earned is removed from the "
                                     "freelancer's average.", "Delete job", lambda j=j: do_delete(j)), "Delete job")])
                holder.content = table(["Client", "Freelancer", "Skill", "Budget", "Status", "Rating", ""],
                                       [150, 150, 190, 90, 120, 110, 60], rows) \
                    if rows else empty_state("WORK_OUTLINE", "No jobs here", "Nothing matches this filter.")

            def set_filter(k):
                flt["v"] = k
                draw()
                page.update()

            draw()
            return ft.Column([slot, chips, card(holder)], spacing=16)

        # ---------------- navigation ----------------
        if role == "freelancer":
            views = {"Dashboard": ("DASHBOARD_OUTLINED", freelancer_home, "Your freelance workspace"),
                     "My Profile": ("PERSON_OUTLINE", profile_view, "Your public portfolio"),
                     "Job Requests": ("ASSIGNMENT_OUTLINED", freelancer_requests_view, "Manage incoming work")}
            badge_tab = "Job Requests"
        elif role == "admin":
            views = {"Dashboard": ("DASHBOARD_OUTLINED", admin_home, "Platform overview"),
                     "Users": ("PEOPLE_OUTLINE", admin_users_view, "Manage accounts"),
                     "Jobs": ("WORK_OUTLINE", admin_jobs_view, "Manage all jobs")}
            badge_tab = None
        else:
            views = {"Dashboard": ("DASHBOARD_OUTLINED", client_home, "Your hiring overview"),
                     "Find Talent": ("SEARCH", find_view, "Get ranked matches for your project"),
                     "Browse": ("PEOPLE_OUTLINE", browse_view, "Explore every freelancer"),
                     "My Jobs": ("WORK_OUTLINE", client_jobs_view, "Track and rate your jobs"),
                     "My Profile": ("PERSON_OUTLINE", client_profile_view, "Your photo and details")}
            badge_tab = "My Jobs"

        def nav_entry(label, icon, active, count=0, on_click=None):
            comp = compact()
            parts = [ft.Container(width=4, height=22, bgcolor=GOLD if active else None, border_radius=2),
                     ft.Icon(I(icon), color=WHITE if active else SIDE, size=20)]
            if not comp:
                parts += [T(label, 14, active, WHITE if active else SIDE), ft.Container(expand=True)]
            if count:
                parts.append(ft.Container(content=T(str(count), 11, True, NAVY_FIXED), bgcolor=GOLD,
                                          border_radius=10, padding=4))
            return ft.Container(content=ft.Row(parts, spacing=12, alignment=CENTER if comp else START,
                                               vertical_alignment=VCENTER),
                                bgcolor=PRIMARY if active else None, border_radius=10, padding=12,
                                on_click=on_click or (lambda e, l=label: switch(l)), ink=True)

        def build_side(active):
            comp = compact()
            entries = [nav_entry(n, ic, n == active, db.notification_count(con, user) if n == badge_tab else 0)
                       for n, (ic, _, _) in views.items()]
            who = ft.Container(content=ft.Row(
                [avatar(user["full_name"], 36, user["id"])] +
                ([ft.Column([T(user["full_name"], 13, True, WHITE), T(role.title(), 11, color=GOLD)], spacing=0,
                            expand=True)] if not comp else []), spacing=10,
                alignment=CENTER if comp else START), padding=8)
            return ft.Container(content=ft.Column([
                ft.Container(content=logo_row(True, 18) if not comp else
                             ft.Row([logo_row(True, 18).controls[0]], alignment=CENTER), padding=6),
                ft.Container(height=14), *entries, ft.Container(expand=True), who,
                nav_entry("Log out", "LOGOUT", False, 0, lambda e: show_login())], spacing=4, expand=True),
                width=76 if comp else 250, bgcolor=NAVY, padding=14)

        def build_top(name):
            c = db.notification_count(con, user)
            bell = ft.Container(content=ft.Row(
                [ft.Icon(I("NOTIFICATIONS_NONE"), color=LINK, size=20)] +
                ([pill(str(c), GOLD, NAVY_FIXED)] if c else []), spacing=0),
                bgcolor=SURFACE2, border_radius=20, padding=8, ink=True,
                on_click=(lambda e: switch(badge_tab)) if badge_tab else None,
                tooltip="Notifications")
            chip_user = ft.Row([avatar(user["full_name"], 34, user["id"])] + (
                [ft.Column([T(user["full_name"], 13, True), T(role.title(), 11, color=MUTED)], spacing=0)]
                if width() >= 760 else []), spacing=10)
            return ft.Container(content=ft.Row([
                icon_button("MENU", lambda e: toggle_side(), "Collapse / expand menu"),
                ft.Column([T(name, 20, True), T(views[name][2], 12, color=MUTED)], spacing=0, expand=True),
                bell, theme_button(), chip_user], spacing=12, vertical_alignment=VCENTER),
                bgcolor=SURFACE, padding=14, border=make_border(BORDER))

        def toggle_side():
            ui_state["collapsed"] = not ui_state["collapsed"]
            switch(current["tab"])

        def switch(name):
            photo_cache.clear()
            current["tab"] = name
            side.content = build_side(name)
            top.content = build_top(name)
            body.content = ft.Column([views[name][1]()], scroll=ft.ScrollMode.AUTO, expand=True)
            page.update()

        shell = ft.Row([side, ft.Column([top, body], expand=True, spacing=0)], expand=True, spacing=0,
                       vertical_alignment=ft.CrossAxisAlignment.STRETCH)
        page.add(ft.Stack([shell, scrim, layer, toast], expand=True))
        switch(tab if tab in views else "Dashboard")

        # ---- live notifications: check for new requests / messages every 3 seconds ----
        token = object()
        ui["watch"] = token
        seen = {"snap": db.notification_snapshot(con, user)}

        def check():
            snap, old = db.notification_snapshot(con, user), seen["snap"]
            changed = snap != old
            if changed:
                seen["snap"] = snap
                if snap["messages"] > old["messages"]:
                    m = db.latest_unread(con, user["id"])
                    if m and chat_open["j"] is None:
                        show_toast(f"New message from {m['sender_name']}: {m['body'][:40]}")
                elif snap["jobs"] > old["jobs"]:
                    show_toast("You have a new job request." if role == "freelancer"
                               else "A job was completed. You can rate it now.")
                elif snap["pay"] > old["pay"]:
                    show_toast("A client sent a payment. Open Job Requests and confirm it." if role == "freelancer"
                               else "Payment confirmed. You can download your files now.")
                j = chat_open["j"]
                if j is not None:                                  # a chat is open: show the new reply in it
                    chat_modal(j, chat_open["box"].value or "")
                    seen["snap"] = db.notification_snapshot(con, user)
                side.content = build_side(current["tab"])
                top.content = build_top(current["tab"])
                if current["tab"] == badge_tab and not layer.visible:
                    body.content = ft.Column([views[current["tab"]][1]()], scroll=ft.ScrollMode.AUTO, expand=True)
            if toast.visible and time.time() > toast_state["until"]:
                toast.visible = False
                changed = True
            if changed:
                page.update()

        async def watch():
            while ui.get("watch") is token:
                await asyncio.sleep(3)
                if ui.get("watch") is not token:
                    break
                try:
                    check()
                except Exception:
                    pass

        def watch_thread():                 # fallback for Flet versions without page.run_task
            while ui.get("watch") is token:
                time.sleep(3)
                try:
                    check()
                except Exception:
                    pass

        try:
            page.run_task(watch)
        except Exception:
            threading.Thread(target=watch_thread, daemon=True).start()

    show_login()


if __name__ == "__main__":
    print("SkillLink build: locked-delivery v4 (file row fixed)")
    # Runs as a website. On a hosting service the PORT variable is set, so it listens on all addresses.
    # Set SKILLINK_DESKTOP=1 to open a desktop window instead.
    run = getattr(ft, "run", None) or ft.app
    if os.environ.get("SKILLINK_DESKTOP"):
        run(main)
    elif "PORT" in os.environ:
        run(main, view=ft.AppView.WEB_BROWSER, port=int(os.environ["PORT"]), host="0.0.0.0")
    else:
        run(main, view=ft.AppView.WEB_BROWSER, port=8550)