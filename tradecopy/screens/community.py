from html import escape

import streamlit as st

from .. import account
from ..theme import panel

SAMPLES = [
    ("TechTrader92", "TT", "Watching $NVDA and $AMD into the new year. Chip demand still looks like the main story."),
    ("ValueHunter", "VH", "Adding slowly to $JNJ. I would rather be early and patient than chase a rally."),
    ("CryptoKing", "CK", "$MSTR and $COIN swing far more than the market. Size positions with that in mind."),
]


def like(post):
    post["liked"] = not post["liked"]


def render():
    s = st.session_state
    if s.posts is None:
        s.posts = [{"id": i, "user": u, "initials": n, "text": t, "liked": False, "replies": [], "sample": True, "time": "Sample post"}
                   for i, (u, n, t) in enumerate(SAMPLES)]
    _, middle, _ = st.columns([1, 2.4, 1])
    with middle:
        with panel("composer"), st.form("compose", border=False, clear_on_submit=True):
            text = st.text_area("Share an idea", height=80, placeholder="Share an idea. Use $ before a symbol, e.g. $AAPL",
                                label_visibility="collapsed")
            if st.form_submit_button("Post", type="primary") and text.strip():
                name = s.prefs["name"] or "You"
                s.posts.insert(0, {"id": f"mine{len(s.posts)}", "user": name, "initials": name[:2].upper(), "text": text.strip(),
                                   "liked": False, "replies": [], "sample": False, "time": account.now()[:16]})
        for post in s.posts:
            with panel(f"post_{post['id']}"):
                body = escape(post["text"]).replace("\n", "<br>")
                replies = "".join(f'<div class="row"><span>{escape(r)}</span></div>' for r in post["replies"])
                st.html(f'<div style="display:flex;gap:10px;align-items:center;margin-bottom:8px"><div class="avatar">'
                        f'{escape(post["initials"])}</div><div><b>{escape(post["user"])}</b><div class="note">{post["time"]}</div>'
                        f'</div></div><div style="line-height:1.5">{body}</div>{replies}')
                a, b, _ = st.columns([1, 1, 3])
                a.button("Liked" if post["liked"] else "Like", key=f"like_{post['id']}", on_click=like, args=(post,),
                         use_container_width=True, icon=":material/favorite:")
                with b.popover("Reply", use_container_width=True):
                    with st.form(f"reply_{post['id']}", border=False, clear_on_submit=True):
                        reply = st.text_input("Your reply")
                        if st.form_submit_button("Send") and reply.strip():
                            post["replies"].append(f"{s.prefs['name'] or 'You'}: {reply.strip()}")
                            st.rerun()
        st.caption("Posts stay on this page only and are cleared when you reload.")
