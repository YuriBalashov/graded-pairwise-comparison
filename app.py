"""GPC reviewer interface. All study data is scoped to a Streamlit session."""
from __future__ import annotations

import html
from copy import deepcopy
from functools import partial
import os
from pathlib import Path
import secrets

import streamlit as st

from gpc_core import (
    default_descriptions, display_score_from_output, load_records, make_output_xlsx,
    output_score_from_display, score_values, workbook_fingerprint, valid_comment,
)
from gpc_progress import judgment_signature, make_progress_payload, new_review, read_progress_payload, timer_transition


st.set_page_config(page_title="Graded Pairwise Comparison", layout="wide")
state = st.session_state
BACKUP_INTERVAL = 20


def initialize_state():
    for k, v in dict(review=None, records=[], workbook_bytes=None, file_name="", epoch=0,
                     settings_epoch=0, action=None, admin_unlocked=False, latest={},
                     points=5, descriptions=default_descriptions(), final=None, restored=False, editing=False, timed=False).items():
        if k not in state:
            state[k] = v


def safe_secret():
    value = os.getenv("GPC_ADMIN_PASSWORD")
    if value:
        return value
    try:
        secret = st.secrets.get("gpc_admin_password", "")
    except FileNotFoundError:
        return ""
    except Exception:
        return None
    return secret if isinstance(secret, str) else None


def new_view():
    # A different widget identity discards stale events, including after a restore.
    state.epoch += 1
    state.editing = False
    state.comment_error = None


def activate(review):
    state.review = review
    state.started = None
    state.checkpoint_revision = review.revision
    state.last_request = None
    state.reminder = None
    state.notice = None
    state.points, state.descriptions = review.points, dict(review.descriptions)
    state.settings_epoch += 1
    state.action = None
    state.final = None
    state.restored = False
    new_view()


def load_uploaded_workbook(upload):
    data = upload.getvalue()
    records, _ = load_records(data, state.points)
    review = new_review(workbook_fingerprint(data), records, state.points, dict(state.descriptions), timed=state.timed)
    make_progress_payload(review)  # check that the review fits the portable format
    state.records, state.workbook_bytes, state.file_name = records, data, upload.name
    activate(review)


def render_admin():
    with st.sidebar.expander("Admin settings"):
        if state.review and draft_pending():
            st.caption("Record or discard the draft first.")
            return
        if not state.admin_unlocked:
            expected = safe_secret()
            if expected is None:
                st.warning("Administrator settings could not be read. Check the secret configuration.")
                return
            if not expected:
                st.caption("No admin password is configured. The standard scale is available.")
                return
            password = st.text_input("Admin password", type="password", key="admin_password")
            if not password:
                return
            if not secrets.compare_digest(password.encode(), expected.encode()):
                st.warning("That password did not match.")
                return
            state.admin_unlocked = True
        st.caption("Unlocked in this tab. Scale and labels are fixed after the first record or restore.")
        if state.review and (state.review.revision or state.restored):
            st.write(f"{state.points} points · settings locked for this review")
            return
        if state.review is None:
            state.timed = st.checkbox("Enable elapsed review time", value=state.timed,
                                      key=f"timing_{state.settings_epoch}")
        options = [3, 5, 7, 9]
        prefix = f"admin_{state.settings_epoch}_"
        points = st.selectbox("Fixed points on the slider", options, index=options.index(state.points),
                              key=prefix + "points")
        if points != state.points:
            state.points, state.descriptions = points, default_descriptions(points)
            new_view()
        labels = {}
        for value in score_values(points):
            label = st.text_input(f"Description for {value}", state.descriptions[value],
                                  max_chars=100, key=f"{prefix}{points}_{value}")
            if not label.strip():
                st.warning("Enter a description for each position. The last valid label is retained.")
            labels[value] = label if label.strip() else state.descriptions[value]
        state.descriptions = labels
        if state.review:
            state.review.points, state.review.descriptions = points, dict(labels)


def render_help():
    with st.expander("How to use GPC"):
        steps, scoring, recovery, admin = st.tabs(["Review", "Scoring key", "Save and resume", "Admin notes"])
        with steps:
            st.markdown("""
1. Open your Excel workbook. To resume, choose your progress JSON in the sidebar **before recording anything**.
2. Read the blue source, then compare A on the left and B on the right. If asked, widen your window or collapse the sidebar. Bring both translations into view. A visit means the pair was shown at least once, without implying you read or evaluated it.
3. Move the slider to favor a side or leave it centered for a tie. Press **Record judgment**, even for zero. An unscored segment has no judgment. Moving the slider alone creates a draft.
4. Use **Previous**, **Next**, the segment list or **Open next unscored**. You may skip a segment. To change a judgment, move the slider and press **Save revision**. Discarding a draft keeps the previous decision.
5. Open **Add comment** only if needed. Refer to A or B as shown. Avoid personal information. **Record judgment** confirms both fields, including a centered zero. On a scored row use **Save revision** to add, edit or clear a comment. **Discard change** abandons both drafts.
6. Verify downloads at reminders and before leaving. Return both the completed XLSX and **final progress JSON** privately to the organizer. Match the review ID and content version in their names.
""")
        with scoring:
            st.markdown("""
Negative values favor A (left). Positive values favor B (right). Larger magnitudes indicate stronger preference.
Both may be poor. Favor the less misleading translation if it is better. Choose zero for no preference. Judge every pair yourself, even if both texts look identical.

Sides are randomized independently for each segment and stay fixed within a review.
The comparison hides the original order, but someone inspecting the input, decoding progress or opening the result can learn it.
Avoid inspecting those files during scoring.

Excel restores the original order. A negative T2–T1 favors the original first translation and a positive value favors the second.
The winner is green, stronger preferences are darker and ties are peach.
""")
        with recovery:
            st.markdown(f"""
**Refreshing or closing can erase the session.** Record or discard the current draft. Choose **Download progress JSON**, then verify the file in your browser's downloads. Keep the latest file with the unchanged input.

A reminder appears every {BACKUP_INTERVAL} confirmed new or changed judgments. Dismissing it saves nothing. Requesting progress or restoring a file restarts the interval. The app cannot verify a disk save.

To resume, open the **exact original workbook**, select your latest JSON in the sidebar, check its review ID and revision, then choose **Restore this review**. Even re-saving the workbook can change its identity.
Remove a wrong JSON to try again. Keep your original and latest progress if you need the organizer's help.
""")
        with admin:
            st.markdown("""
Local execution processes files on this computer. On Streamlit Community Cloud, uploads go to the hosted app. Use only a location approved for the material. In both cases progress requires manual downloads.

Configure the administrator secret privately. Unlock **Admin settings** before scoring to choose 3, 5, 7 or 9 points and edit labels.
Verify the settings before restoring nonstandard progress. Settings apply only in this session.
Enable elapsed review time before choosing a workbook if requested. It includes reading, comments and unpaused idle time. Pause for breaks. Measurement ends at first completion and cannot determine attention.
Unlocking settings does not restrict app access or authenticate a progress file.
""")


def slider_key():
    return f"score_{state.epoch}"


def current_value():
    r = state.review
    key = r.ids[r.cursor]
    return display_score_from_output(r.scores[key], r.orders[key])


def draft_pending():
    return state.editing or state.get(slider_key(), current_value()) != current_value()


def navigate(index, epoch):
    r = state.review
    if r and epoch == state.epoch and not state.action and r.timing != "paused" and type(index) is int and not draft_pending() and 0 <= index < len(r.ids):
        r.cursor = index
        new_view()


def pick_segment(key, epoch):
    if epoch == state.epoch:
        navigate(state[key], epoch)


def edit_comment(epoch):
    if epoch == state.epoch and state.review and state.review.timing != "paused":
        state.editing = True
        state.comment_error = None


def discard(epoch):
    if epoch == state.epoch:
        new_view()


def record(epoch, index, editing=False):
    r = state.review
    if r is None or epoch != state.epoch or r.cursor != index or state.action or state.editing != editing:
        return
    key = r.ids[index]
    display = state.get(slider_key(), current_value())
    if not r.visited[key] or r.timing in ("paused", "waiting"):
        return
    comment = state[f"comment_{epoch}"] if state.editing else r.comments[key]
    if not valid_comment(comment):
        state.comment_error = "Last save rejected. Use at most 250 characters without unsupported control characters, then save again."
        return
    previous = r.revision
    if not r.record(index, output_score_from_display(display, r.orders[key]), comment):
        new_view()
        return
    if r.completed == len(r.ids):
        state.started = timer_transition(r, state.started, "finish")
    if previous != r.revision and (r.revision - state.checkpoint_revision) % BACKUP_INTERVAL == 0:
        state.reminder = r.revision
    remember(r)
    state.final = None
    new_view()


def remember(r):
    state.latest[r.experiment] = (
        r.content_version, judgment_signature(r), bytes(r.visited[k] for k in r.ids),
        r.revision, judgment_signature(r, include_comments=False),
    )


def request_action(action, epoch):
    if state.review and epoch == state.epoch and not draft_pending():
        state.action = action


def confirm_action():
    r = state.review
    if state.action == "reset":
        blank = new_review(r.fingerprint, state.records, r.points, dict(r.descriptions),
                           timed=r.timing in ("waiting", "running", "paused", "complete"))
        blank.orders = dict(r.orders)
        activate(blank)
    elif state.action == "close":
        state.records, state.workbook_bytes, state.file_name = [], None, ""
        state.review, state.final, state.action = None, None, None
        state.points, state.descriptions = 5, default_descriptions()
        state.settings_epoch += 1
        state.restored = state.timed = False
        state.started = None
        new_view()


def file_stem(r):
    return f"gpc-{r.experiment}-v{r.content_version}"


def checkpoint_requested(experiment, revision, version):
    # A button event confirms the request only. The browser controls file saving.
    r = state.review
    if r is None or draft_pending() or (r.experiment, r.content_version) != (experiment, version):
        return
    state.checkpoint_revision = state.last_request = revision
    state.reminder = None
    state.notice = f"Progress download requested at revision {revision}. Verify the file in your downloads."


def dismiss_reminder():
    state.notice = "Reminder dismissed. No backup was requested."


def render_progress_download():
    try:
        r = state.review
        # Freeze the content now. A running interval is sampled at the actual request.
        payload = (partial(make_progress_payload, deepcopy(r), state.started)
                   if r.timing == "running" else make_progress_payload(r))
    except ValueError as exc:
        st.error(str(exc))
        return
    st.download_button("Download progress JSON", payload, file_name=file_stem(r) + "-progress.json",
                       mime="application/json", width="stretch", on_click=checkpoint_requested,
                       args=(r.experiment, r.revision, r.content_version))


def confirm_panel():
    reset = state.action == "reset"
    st.warning("Starting over clears judgments and visit records and keeps the same sides." if reset else
               "Closing removes the workbook, judgments and visit records from this tab.")
    st.write("Download progress first if you might need these judgments or visit records.")
    show_notice()
    render_progress_download()
    yes, no = st.columns(2)
    yes.button("Confirm start over" if reset else "Confirm close", on_click=confirm_action)
    no.button("Cancel", on_click=request_action, args=(None, state.epoch))


def render_resume():
    """Offer restore only before any judgments, with preview and explicit consent."""
    active = state.review
    if active.revision or state.restored or draft_pending():
        return False
    uploaded = st.sidebar.file_uploader("Resume from progress JSON", type=["json"],
                                        key=f"restore_{state.settings_epoch}", max_upload_size=8)
    if uploaded is None:
        return False
    try:
        data = uploaded.getvalue()
        candidate = read_progress_payload(data, active, state.admin_unlocked)
        number, signature, seen, decisions, score_signature = state.latest.get(
            candidate.experiment, (-1, None, b"", -1, None))
        if candidate.content_version < number or candidate.revision < decisions:
            raise ValueError("A newer revision was used in this tab. Choose the latest progress file.")
        same_content = candidate.content_version == number and number > 0
        same_decisions = candidate.revision == decisions and decisions > 0
        if ((same_content and judgment_signature(candidate) != signature) or
                (same_decisions and judgment_signature(candidate, include_comments=False) != score_signature)):
            raise ValueError("This revision conflicts with work seen in this tab. Verify the correct file.")
        if any(visited and not candidate.visited[key] for key, visited in zip(candidate.ids, seen)):
            raise ValueError("This file would lose visits already recorded in this tab. Choose the latest file.")
    except ValueError as exc:
        st.error(str(exc))
        st.info("Remove this JSON to continue, or choose a different checkpoint. No judgments changed.")
        return True
    st.subheader("Check the review before restoring")
    st.write(f"Review {candidate.experiment[:12]} · revision {candidate.revision} · "
             f"{candidate.completed} of {len(candidate.ids)} recorded · {candidate.points} points")
    st.caption(f"Content version {candidate.content_version} · elapsed review time {candidate.timing}")
    if candidate.timing in ("paused", "waiting"):
        timing_disclosure()
    st.caption(f"Started or last edited {candidate.updated}. Check the ID and revision against your latest download.")
    if candidate.descriptions != active.descriptions:
        for number, label in sorted(candidate.descriptions.items()):
            st.text(f"{number}   {label}")
    st.info("Only restore your own latest progress. Remove the JSON in the sidebar to cancel.")
    if st.button("Restore this review", key="apply_" + workbook_fingerprint(data), type="primary"):
        activate(candidate)
        state.restored = True
        remember(candidate)
        st.rerun()
    return True


def render_sidebar():
    r = state.review
    total = len(r.ids)
    never, unscored, done = r.progress_counts
    draft = draft_pending()
    st.sidebar.metric("Segments recorded", f"{done} / {total}")
    st.sidebar.progress(done / total)
    st.sidebar.caption(f"Not yet viewed {never} · Viewed but unscored {unscored}")
    anchor = "restore" if state.restored else "start"
    if state.last_request is not None:
        anchor = "download request"
    changes = r.revision - state.checkpoint_revision
    unit = "change" if changes == 1 else "changes"
    st.sidebar.caption(f"{changes} confirmed {unit} since {anchor}")
    st.sidebar.caption(f"Review {r.experiment[:12]} · revision {r.revision} · content v{r.content_version}")
    # Keep the selectbox options stable when the browser acknowledges a first
    # view. Changing the current label in place can return the old label as text.
    labels = [f"{key} · {'recorded' if r.scores[key] is not None else 'unscored'}" for key in r.ids]
    picker = f"picker_{state.epoch}"
    st.sidebar.selectbox("Open segment", range(total), index=r.cursor, format_func=labels.__getitem__,
                         key=picker, on_change=pick_segment, args=(picker, state.epoch), disabled=draft)
    prev, nxt = st.sidebar.columns(2)
    prev.button("Previous", width="stretch", disabled=draft or r.cursor == 0,
                on_click=navigate, args=(r.cursor - 1, state.epoch), key=f"prev_{state.epoch}")
    nxt.button("Next", width="stretch", disabled=draft or r.cursor == total - 1,
               on_click=navigate, args=(r.cursor + 1, state.epoch), key=f"next_{state.epoch}")
    target = next(((r.cursor+i) % total for i in range(1, total+1)
                   if r.scores[r.ids[(r.cursor+i) % total]] is None), None)
    st.sidebar.button("Open next unscored", width="stretch", disabled=draft or target is None,
                      on_click=navigate, args=(target, state.epoch), key=f"skip_{state.epoch}")
    if draft:
        st.sidebar.info("Save or discard your draft before moving.")
    st.sidebar.button("Start over with this workbook", width="stretch", disabled=draft,
                      on_click=request_action, args=("reset", state.epoch))
    st.sidebar.button("Close workbook", width="stretch", disabled=draft,
                      on_click=request_action, args=("close", state.epoch))


def presentation_signal(epoch):
    """Acknowledge visible cards, never a script run or a hidden narrow-screen panel.

    No text or assignments enter the component. Old triggers cannot acknowledge a
    different row. The mount exists only while the current row has not been seen.
    """
    observer = st.components.v2.component(
        "gpc_presentation",
        js="""
        export default function ({data, parentElement, setTriggerValue}) {
          const doc = parentElement.ownerDocument;
          let frame, finished = false, watched;
          const stop = () => {
            finished = true;
            cancelAnimationFrame(frame);
            if (watched) watched.disconnect();
            doc.removeEventListener("visibilitychange", test);
          };
          function pair() {
            return doc.querySelector('[data-gpc-view="' + data + '"]');
          }
          const visible = new Set();
          function test() {
            if (finished || doc.hidden || visible.size !== 2) return;
            const target = pair();
            if (!target || !Array.from(visible).every(card => target.contains(card) &&
                card.getClientRects().length && getComputedStyle(card).visibility === "visible")) return;
            stop();
            setTriggerValue("presented", data);
          }
          function attach() {
            if (finished) return;
            const cards = pair()?.querySelectorAll(".gpc-translation .gpc-text");
            if (cards?.length !== 2) {
              frame = requestAnimationFrame(attach);
              return;
            }
            // Includes clipping by the scrolling area and display:none on small screens.
            watched = new IntersectionObserver(entries => {
              for (const e of entries) {
                if (e.isIntersecting && e.intersectionRect.width > 0 && e.intersectionRect.height > 0)
                  visible.add(e.target);
                else visible.delete(e.target);
              }
              test();
            }, {threshold: [0, 0.00001]});
            cards.forEach(card => watched.observe(card));
            doc.addEventListener("visibilitychange", test);
          }
          frame = requestAnimationFrame(attach);
          return stop;
        }
        """,
    )
    result = observer(key=f"present_{epoch}", data=str(epoch), on_presented_change=lambda: None)
    return result.presented == str(epoch)


def timing_disclosure():
    st.info("Elapsed review time is enabled. It starts when the first pair appears and includes "
            "reading, navigation, comments and unpaused idle time. Pause for breaks. "
            "It stops at first completion and cannot measure attention.")


def toggle_time(action, epoch):
    if state.review and state.epoch == epoch and not draft_pending() and not state.action:
        state.started = timer_transition(state.review, state.started, action)
        new_view()


def comment_counter(epoch):
    # Count Unicode code points locally. The browser sends the text only on submit.
    counter = st.components.v2.component("gpc_count", js="""
    export default function({parentElement, data}) {
      const doc = parentElement.ownerDocument;
      // Streamlit can replace either DOM node after a validation error.
      const selector = ".st-key-comment_" + data + " textarea";
      function update(event) {
        if (event && !event.target.matches(selector)) return;
        const field = doc.querySelector(selector);
        const label = doc.querySelector('[data-count-view="' + data + '"]');
        if (!field || !label) return;
        const n = Array.from(field.value).length;
        const text = n + " / 250" + (n > 250 ? " · Shorten before saving" : "");
        if (label.textContent !== text) label.textContent = text;
      }
      doc.addEventListener("input", update, true);
      const observer = new MutationObserver(() => update());
      observer.observe(doc.body, {childList: true, subtree: true});
      update();
      return () => {
        doc.removeEventListener("input", update, true);
        observer.disconnect();
      };
    }
    """)
    counter(key=f"count_{epoch}", data=str(epoch))


def scoring_controls(r, key, recorded):
    epoch = state.epoch
    label = "Save revision" if recorded else "Record judgment"
    if state.editing:
        # Keep form edits local until an explicit click, including the focused field.
        st.caption("Comment only if the score misses something important. One short sentence "
                   "is enough. Refer to A or B as displayed.")
        if state.comment_error:
            st.error(state.comment_error)
        with st.form(f"editor_{epoch}", enter_to_submit=False):
            value = st.text_area("Optional comment", value=r.comments[key], key=f"comment_{epoch}",
                                 height=90)
            st.html(f'<small data-count-view="{epoch}">{len(value)} / 250</small>')
            if not recorded:
                st.caption("Record judgment also confirms the selected score, including zero.")
            save, cancel = st.columns(2)
            save.form_submit_button(label, type="primary", on_click=record,
                                    args=(epoch, r.cursor, True), key=f"commit_{epoch}", width="stretch")
            cancel.form_submit_button("Discard change", on_click=discard, args=(epoch,),
                                      key=f"cancel_{epoch}", width="stretch")
        comment_counter(epoch)
        return
    changed = draft_pending()
    if not r.visited[key]:
        st.caption("Bring both translations into view to enable scoring.")
    elif changed:
        st.caption("Draft only. Record this position or discard the change.")
    elif not recorded:
        st.caption("Zero is a tie only when recorded. You can skip this segment without scoring.")
    else:
        st.caption("Move the slider or edit a comment and save a revision.")
    save, other = st.columns(2)
    save.button(label, type="primary", disabled=not r.visited[key] or (recorded and not changed),
                on_click=record, args=(epoch, r.cursor), key=f"record_{epoch}", width="stretch")
    other.button("Saved comment · view or edit" if r.comments[key] else "Add comment (optional)",
                 disabled=not r.visited[key], on_click=edit_comment, args=(epoch,),
                 key=f"edit_{epoch}", width="stretch")
    if changed:
        st.button("Discard change", on_click=discard, args=(epoch,), key=f"discard_{epoch}")


def show_comparison():
    r = state.review
    item = state.records[r.cursor]
    key = item["id"]
    left_is_t1 = r.orders[key]
    left_text = item["t1"] if left_is_t1 else item["t2"]
    right_text = item["t2"] if left_is_t1 else item["t1"]
    values = score_values(r.points)
    recorded = r.scores[key] is not None
    status = "Unscored"
    if recorded:
        status = f"Recorded at {current_value():+d}" if current_value() else "Recorded tie (0)"
    st.html(f'<h3>Segment {html.escape(key)} · {status}</h3>')
    minimum = max(480, r.points * 98)
    st.html("""
<style>
.gpc-source,.gpc-translation { padding:1rem 1.2rem; border-radius:.45rem; min-width:0; }
.gpc-source { background:#E8F1FB; border-left:6px solid #1F4E79; color:#17365D; text-align:center; font-size:1.2rem; }
.gpc-label { font-size:.9rem; font-weight:700; margin-bottom:.4rem; }
.gpc-pair { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:1.1rem; margin-top:1rem; }
.gpc-translation { background:#FFF7E6; border-top:5px solid #C55A11; color:#7F3108; font-size:1.12rem; }
.gpc-text { white-space:pre-wrap; overflow-wrap:anywhere; line-height:1.45; }
.gpc-ticks { display:grid; font-weight:700; text-align:center; padding:0 6px; line-height:1.25; overflow-wrap:anywhere; }
.gpc-ticks span:first-child {text-align:left}
.gpc-ticks span:last-child {text-align:right}
.gpc-definitions { font-size:.88rem; }
.st-key-comparison {container-type:inline-size;}
.gpc-narrow { display:none; }
@container (width < """ + str(minimum) + """px) {
    .st-key-grading { display:none !important; }
    .gpc-narrow {display:block; color:#8B3414; background:#FFF1D6; padding:1rem; border-radius:.4rem}
}
</style>""")
    def card(label, value, style):
        return (f'<div class="{style}"><div class="gpc-label">{label}</div>'
                f'<div class="gpc-text" dir="auto">{html.escape(value)}</div></div>')

    def ticks(labels, cls):
        columns = f"0.5fr repeat({r.points-2},1fr) 0.5fr"
        spans = "".join(f"<span>{html.escape(str(label))}</span>" for label in labels)
        st.html(f'<div class="gpc-ticks {cls}" style="grid-template-columns:{columns}">{spans}</div>')

    with st.container(key="comparison"):
        st.html('<div class="gpc-narrow">Widen this window or collapse the sidebar to compare both translations and score.</div>')
        with st.container(key="grading", gap="xsmall"):
            st.html(card("Source sentence", item["source"], "gpc-source") +
                    f'<div class="gpc-pair" data-gpc-view="{state.epoch}">' +
                    card("Translation A · left", left_text, "gpc-translation") +
                    card("Translation B · right", right_text, "gpc-translation") + '</div>')
            if not r.visited[key] and presentation_signal(state.epoch):
                r.visited[key] = True
                remember(r)
                state.started = timer_transition(r, state.started, "visible")
            st.markdown("**Which translation is better, and by how much?** Both may be poor. Choose 0 if neither is better.")
            ticks(values, "")
            widget = slider_key()
            # Set the browser default too. The fallback minimum can win the first visibility rerun.
            st.slider("Quality difference", min_value=values[0], max_value=values[-1],
                      value=current_value(), step=1, key=widget, label_visibility="collapsed", disabled=not r.visited[key])
            ticks([r.descriptions[v] for v in values], "gpc-definitions")
            scoring_controls(r, key, recorded)


def show_notice():
    if state.notice:
        st.info(state.notice)
        state.notice = None


def render_downloads():
    r = state.review
    # Consume this event once. Dismissing it leaves the interval unchanged.
    due = state.reminder == r.revision
    state.reminder = None
    if due:
        st.warning(f"Backup reminder · {r.revision - state.checkpoint_revision} confirmed changes. "
                   "Download progress now and verify the file.")
        save, later = st.columns(2)
        with save:
            render_progress_download()
        later.button("Dismiss reminder", on_click=dismiss_reminder)
    show_notice()
    st.divider()
    st.subheader("Save your work")
    st.caption(f"Review {r.experiment[:12]} · revision {r.revision} · {r.completed} of {len(r.ids)} recorded")
    if draft_pending():
        st.warning("Record or discard the current draft to enable downloads.")
        return
    st.write("Download progress before closing or refreshing. This tab is temporary.")
    if not due:
        render_progress_download()
    remaining = len(r.ids) - r.completed
    if remaining:
        noun = "judgment" if remaining == 1 else "judgments"
        st.caption(f"Record {remaining} more {noun} to enable the completed Excel file.")
        return
    st.success("All segments are recorded. Download the completed workbook. It reveals the original order. "
               "Also download the final progress JSON. Match the review ID and version in both filenames.")
    if state.final is None:
        try:
            state.final = make_output_xlsx(state.workbook_bytes, state.records, r.scores, r.points, r.comments)
        except Exception:
            st.error("Excel verification failed. Keep your progress JSON and contact the study organizer.")
            return
    st.download_button("Download completed XLSX", state.final, file_name=file_stem(r) + "-output.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       width="stretch", on_click="ignore")


def render_demo_panel():
    assets = (
        ("Download demo workbook", "examples/GPC_demo_EN-RU.xlsx",
         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "demo_workbook"),
        ("Quick start (PDF)", "docs/Quick_Start.pdf", "application/pdf", "demo_quick_start"),
    )
    with st.container(border=True):
        st.subheader("Try GPC")
        st.write("Download six synthetic English–Russian examples, then upload the workbook below. "
                 "No knowledge of Russian is needed to try the controls.")
        with st.container(horizontal=True):
            for label, relative, mime, key in assets:
                try:
                    path = Path(__file__).resolve().parent / relative
                    data = path.read_bytes()
                except OSError:
                    data = None
                if data:
                    st.download_button(label, data, file_name=path.name, mime=mime,
                                       key=key, on_click="ignore")
                else:
                    st.caption(f"“{label}” is unavailable. You can still upload your own workbook.")
        st.markdown("**Privacy** · On a public demo, use the sample or other nonconfidential material only. "
                    "Uploads go to the server running the app, which is your computer when you run it locally. "
                    "Download progress before leaving. There is no autosave.")


def main():
    initialize_state()
    st.title("Graded Pairwise Comparison")
    st.sidebar.title("GPC review")
    if state.review:
        st.sidebar.text(f"Active workbook\n{state.file_name}")
    if state.action:
        confirm_panel()
        return

    render_admin()
    render_help()
    if state.review is None:
        render_demo_panel()
        if state.timed:
            timing_disclosure()
        st.write("Open the original workbook to start or resume a review.")
        st.caption("First worksheet · ID, Source, Translation 1, Translation 2, T2–T1. Use a clean study copy. "
                   "Previous Excel scores do not count as judgments. To resume, also provide your progress JSON.")
        upload = st.file_uploader("Choose Excel workbook", type=["xlsx"], max_upload_size=10,
                                  key=f"input_{state.epoch}")
        if upload is not None:
            try:
                load_uploaded_workbook(upload)
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.rerun()
        return
    if render_resume():
        return
    if not state.review.revision and any(r["input_score"] is not None for r in state.records):
        st.info("This workbook contains previous scores. They are ignored for a new review. "
                "To resume your own work, use your matching progress JSON.")
    if state.review.timing == "paused":
        st.info("Elapsed review time paused. Resume to see the comparison.")
        st.button("Resume", on_click=toggle_time, args=("resume", state.epoch))
        render_downloads()
        return
    show_comparison()
    if state.review.timing == "running":
        st.sidebar.button("Pause", disabled=draft_pending(), on_click=toggle_time,
                          args=("pause", state.epoch), help="Pause elapsed review time and hide the pair.")
    elif state.review.timing == "complete":
        st.sidebar.caption("Elapsed review time stopped at first completion.")
    render_sidebar()
    render_downloads()


if __name__ == "__main__":
    main()

