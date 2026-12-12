"""Telegram interface — chat + files + study tasks + reminders + owner commands.

Understands TEXT (emojis + deep answers), LINKS (typed: web/pdf/youtube/chatgpt),
PHOTOS (vision), VOICE notes (transcribe → think → voice MP3 reply), DOCUMENTS
(PDF/DOCX/PPTX/TXT into a per-chat file SESSION), VIDEO (transcript + frames).

Study flow: send files (they accumulate in the session) → say what to do
("Make Unit 1 notes, exam tomorrow") → background task with progress bar →
text + generated PDF. File without instruction → asks what to do (file-first).

Roles (by numeric Telegram ID, never username alone): OWNER > AUTHORIZED >
NORMAL. Owner binds on first sighting. Uploads + study = owner/authorized only.
Owner commands: /status /tasks /cancel /reminders /files /models /id /users /help.

Long tasks run in background threads (bot stays responsive), report progress
by EDITING one message, support /cancel, persist reminders across restarts.

Run:  python main.py --serve telegram
Stop:  Ctrl+C
"""
from __future__ import annotations

import json
import os
import re
import threading
import time

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger
from app.integrations.responder import Responder
from app.integrations.telegram import TelegramClient, TelegramError
from app.security.roles import Role, can_dangerous, can_upload, resolve_role
from app.tasks import TaskState, manager

log = get_logger("integrations.telegram_listener")

STATE_FILE = PROJECT_ROOT / "data" / "telegram_state.json"
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "40"))


def poll_timeout() -> int:
    return max(5, min(int(os.getenv("TELEGRAM_POLL_TIMEOUT", "30")), 50))


def allowed_chats() -> set[str] | None:
    raw = os.getenv("TELEGRAM_ALLOWED_CHATS", "*").strip()
    if raw == "*" or not raw:
        return None  # everyone
    return {c.strip() for c in raw.split(",") if c.strip()}


def _load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"offset": None}


def _owner_first(updates: list) -> list:
    """Owner's messages jump the queue — answered before strangers' in each batch."""
    from app.memory.profile import is_owner

    def _rank(u: dict) -> int:
        frm = ((u.get("message") or {}).get("from") or {})
        return 0 if is_owner(frm.get("username") or "") else 1

    return sorted(updates, key=_rank)  # stable sort: relative order otherwise kept


def _save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def title_hint(answer: str) -> str:
    """Content-derived validation needle (never the user's instruction)."""
    import re
    for line in (answer or "").splitlines():
        s = re.sub(r"^#{1,4}\s*", "", line.strip())
        s = re.sub(r"^(\-|\*|\d+[.)])\s+", "", s)
        if len(s) > 10:
            return s[:40]
    return ""


ASK_MENU = ("📄 Mil gaya! Isse kya karu? 🤔\n"
            "1. Summarize karo\n2. Explain karo\n3. Notes banao\n"
            "4. Exam notes (important points)\n5. PYQ nikalo\n6. PDF notes banao\n"
            "7. Kuch aur (likhkar batao)")


class TelegramListener:
    def __init__(self, client: TelegramClient | None = None, responder: Responder | None = None):
        self.client = client or TelegramClient()
        self.responder = responder or Responder()
        self.state = _load_state()
        self.running = False
        self._reminder_thread: threading.Thread | None = None

    def _media_dir(self):
        d = PROJECT_ROOT / "data" / "media"
        d.mkdir(parents=True, exist_ok=True)
        return d

    # -- small helpers ---------------------------------------------------
    def _progress(self, chat_id: str, text: str) -> int | None:
        try:
            return self.client.send(chat_id, text).get("message_id")
        except Exception:
            return None

    def _edit_progress(self, chat_id: str, mid: int | None, text: str) -> None:
        if mid:
            try:
                self.client.edit_message(chat_id, mid, text)
            except Exception:
                pass

    @staticmethod
    def _bar(pct: int) -> str:
        n = max(0, min(10, pct // 10))
        return "█" * n + "░" * (10 - n)

    def _role(self, frm: dict) -> tuple[Role, bool, str]:
        role = resolve_role(frm.get("id", ""), frm.get("username") or "")
        who = "Basant (owner)" if role == Role.OWNER else (
            frm.get("username") or frm.get("first_name") or "user")
        return role, role == Role.OWNER, str(who)

    # -- voice / photo (preserved) ----------------------------------------
    def _handle_voice(self, msg: dict, chat_id: str, who: str, owner: bool = False) -> str:
        """Voice note → transcribe → think → reply text + voice MP3."""
        from app.integrations import voice as voice_mod
        v = msg.get("voice") or msg.get("audio") or {}
        try:
            local = self._media_dir() / f"in_{chat_id}_{v.get('file_id', 'x')[:16]}.oga"
            self.client.download_file(v.get("file_id", ""), local)
            heard = voice_mod.transcribe_file(local)
        except Exception as e:
            log.error("Voice input failed: %s", e)
            self.client.send(chat_id, "🎤 Voice note mila, par sun nahi paya. Thodi der me dobara bhejo! 🙏")
            return ""
        log.info("Heard in %s: %s", chat_id, heard[:120])

        # Voice image generation routing
        from app.visual import is_visual_request
        if is_visual_request(heard):
            self.client.send(chat_id, "🎨 Samajh gaya (voice) — photo bana raha hoon… ⏳")
            self._start_visual_task(chat_id, who, heard, [], "")
            return heard

        answer = self.responder.reply(f"tg:{chat_id}", f"[voice message] {heard}", who=who, voice=True, owner=owner)
        self.client.send(chat_id, answer)
        try:
            mp3 = self._media_dir() / f"out_{chat_id}_{int(time.time())}.mp3"
            voice_mod.speak_to_mp3(answer, mp3)
            self.client.send_audio(chat_id, mp3, caption="🔊 Voice reply")
            mp3.unlink(missing_ok=True)
        except Exception as e:
            log.error("Voice reply failed (text already sent): %s", e)
        return answer

    def _save_ref(self, chat_id: str, local) -> str | None:
        """Keep the latest photo as edit reference ('it') — session-scoped, temp."""
        from pathlib import Path
        import shutil
        try:
            if Path(str(local)).stat().st_size > 5 * 1024 * 1024:
                return None
            from app.documents.session import FileSession
            dest = FileSession(chat_id).dir / "ref_last.jpg"
            shutil.copy(local, dest)
            return str(dest)
        except Exception:
            return None

    def _handle_photo(self, msg: dict, chat_id: str, who: str, owner: bool = False) -> str:
        """Photo → local vision describes → discuss."""
        from app.integrations import vision as vision_mod
        photos = msg.get("photo") or []
        if not photos:
            return ""
        best = max(photos, key=lambda p: p.get("file_size", 0))
        caption = (msg.get("caption") or "").strip()
        try:
            local = self._media_dir() / f"img_{chat_id}_{best.get('file_id', 'x')[:16]}.jpg"
            self.client.download_file(best.get("file_id", ""), local)
            ref = self._save_ref(chat_id, local)
            seen = vision_mod.describe_image(local, caption)
            local.unlink(missing_ok=True)
        except Exception as e:
            log.error("Photo handling failed: %s", e)
            self.client.send(chat_id, "🖼️ Photo mili, par dekh nahi paya. Thodi der me dobara bhejo! 🙏")
            return ""
        # caption is an edit command ("make this cinematic") → visual pipeline
        from app.visual import is_visual_request
        if caption and ref and is_visual_request(caption):
            self.client.send(chat_id, "🎨 Samajh gaya — photo par kaam shuru… ⏳")
            self._start_visual_task(chat_id, who, caption, [ref], "")
            return caption
        text = f"[photo] {caption}\n[what ROXI sees in the photo] {seen}" if caption else f"[photo]\n[what ROXI sees in the photo] {seen}"
        answer = self.responder.reply(f"tg:{chat_id}", text, who=who, owner=owner)
        self.client.send(chat_id, answer)
        return answer

    # -- documents ---------------------------------------------------------
    def _handle_document(self, msg: dict, chat_id: str, who: str, role: Role) -> bool:
        from app.documents.session import FileSession
        d = msg.get("document") or {}
        caption = (msg.get("caption") or "").strip()
        fname = d.get("file_name", "file")
        size = d.get("file_size", 0)
        if size > MAX_FILE_MB * 1024 * 1024:
            self.client.send(chat_id, f"⚠️ File bahut badi ({size // 1048576} MB > {MAX_FILE_MB} MB). Chhoti file bhejo.")
            return True
        try:
            tmp = self._media_dir() / f"up_{chat_id}_{d.get('file_id', 'x')[:16]}_{fname[:60]}"
            self.client.download_file(d.get("file_id", ""), tmp)
            sess = FileSession(chat_id)
            stored = sess.add_file(tmp, fname)
            tmp.unlink(missing_ok=True)
        except Exception as e:
            log.error("Document download failed: %s", e)
            self.client.send(chat_id, f"⚠️ File download nahi ho payi: {e}")
            return True
        n = len(sess.files())
        if caption:
            self.client.send(chat_id, f"📄 `{fname}` session me jud gaya ({n} files). Kaam shuru karta hoon… ⏳")
            self._start_study_task(chat_id, who, role, caption)
        else:
            self.client.send(chat_id, f"📄 `{fname}` mil gaya! (session me {n} files)\n\n{ASK_MENU}")
        return True

    def _handle_video(self, msg: dict, chat_id: str, who: str, role: Role) -> bool:
        v = msg.get("video") or msg.get("video_note") or {}
        caption = (msg.get("caption") or "").strip()
        task = manager.create(chat_id, f"Video analysis ({v.get('file_name', 'video')})")
        mid = self._progress(chat_id, f"🎬 Video mila! Task #{task.id}\n📥 Downloading...")
        threading.Thread(target=self._run_video_task,
                         args=(task.id, chat_id, v.get("file_id", ""), caption, mid),
                         daemon=True).start()
        return True

    def _run_video_task(self, task_id: int, chat_id: str, file_id: str, question: str, mid: int | None) -> None:
        from app.media import analyze_video
        t = manager.get(task_id)
        try:
            manager.update(task_id, TaskState.DOWNLOADING, 10, "video download")
            local = self._media_dir() / f"vid_{chat_id}_{task_id}.mp4"
            self.client.download_file(file_id, local)
            if t.cancel.is_set():
                return manager.update(task_id, TaskState.CANCELLED)
            self._edit_progress(chat_id, mid, f"🎬 Task #{task_id}\n🎧 Transcribing + frames...\n{self._bar(40)} 40%")
            manager.update(task_id, TaskState.PROCESSING, 40, "transcribe+frames")
            out = analyze_video(local, question)
            local.unlink(missing_ok=True)
            if t.cancel.is_set():
                return manager.update(task_id, TaskState.CANCELLED)
            manager.update(task_id, TaskState.COMPLETED, 100)
            self._edit_progress(chat_id, mid, f"✅ Video analysis done!")
            self._send_long(chat_id, out)
        except Exception as e:
            manager.update(task_id, TaskState.FAILED, detail=str(e)[:200])
            self._edit_progress(chat_id, mid, f"❌ Task #{task_id} failed.")
            self.client.send(chat_id, f"⚠️ Video analysis fail: {e}\nKya try kiya: download+transcribe. Audio wali file bhejo ya dobara try karo.")

    # -- study tasks ---------------------------------------------------------
    def _start_study_task(self, chat_id: str, who: str, role: Role, instruction: str) -> None:
        from app.documents.session import FileSession
        sess = FileSession(chat_id)
        n = len(sess.files())
        if not n:
            self.client.send(chat_id, "📂 Session me files nahi hain — web research + knowledge se bana raha hoon. (Best result ke liye PDFs bhej sakte ho 🙂)")
        # image output → Visual Engine (documents + refs + progress)
        if re.search(r"(image|poster|diagram|mind.?map|flowchart|infograph|thumbnail|wallpaper|banner|tasveer|cheat.?sheet|upscale|sharper|background|cinematic|version|variation)", instruction.lower()):
            self._start_visual_task(chat_id, who, instruction, [], "")
            return
        task = manager.create(chat_id, instruction[:80])
        mid = self._progress(chat_id, f"📚 Task #{task.id}: {instruction[:80]}\n" + ("📂 Files padh raha hoon…" if n else "🌐 Research se content la raha hoon…"))
        threading.Thread(target=self._run_study_task,
                         args=(task.id, chat_id, who, instruction, mid), daemon=True).start()

    def _send_long(self, chat_id: str, text: str) -> None:
        for i in range(0, len(text), 3900):
            self.client.send(chat_id, text[i:i + 3900])

    def _run_study_task(self, task_id: int, chat_id: str, who: str, instruction: str, mid: int | None) -> None:
        from app.documents.session import FileSession
        from app.models.router import ModelRouter
        from app.study import build_notes
        from app.study.pdfgen import generate_pdf, validate_pdf
        from app.study.pyq import analyze_pyqs
        from app.web import classify_url, research
        t0, t = time.time(), manager.get(task_id)
        router = ModelRouter()
        answer = ""  # delivered as text even if PDF step fails later

        def prog(state: TaskState, pct: int, detail: str) -> bool:
            manager.update(task_id, state, pct, detail)
            self._edit_progress(chat_id, mid,
                                f"📚 Task #{task_id}\n{detail}\n{self._bar(pct)} {pct}%\n⏳ {int(time.time() - t0)}s elapsed")
            return t.cancel.is_set()

        try:
            sess = FileSession(chat_id)
            if prog(TaskState.EXTRACTING, 10, "📄 Files padh raha hoon..."):
                return
            docs_text, docs = sess.combined_text()
            if prog(TaskState.ANALYZING, 35, f"🔎 {len(docs)} docs, {sum(d.page_count for d in docs)} pages analyze..."):
                return
            web_text, sources = "", []
            # Research default-ON: always when no files, or when asked / gaps likely.
            if not docs or re.search(r"(research|missing|syllabus|web|internet|latest|pyq|unit|chapter|notes|explain)", instruction.lower()):
                if prog(TaskState.SEARCHING, 55, "🌐 Web research..."):
                    return
                topic = instruction[:120]
                web_text, sources = research(f"{topic} engineering notes")
            if prog(TaskState.PROCESSING, 70, "🧠 Notes bana raha hoon..."):
                return
            if re.search(r"(pyq|previous year|question paper|important questions)", instruction.lower()):
                answer = "📊 **PYQ Analysis**\n\n" + analyze_pyqs(docs_text)
                answer += "\n\n---\n"
            else:
                answer = ""
            answer += build_notes(router, docs_text, instruction, web_text)
            if sources:
                answer += "\n\n🌐 **Sources:**\n" + "\n".join(f"- {s}" for s in sources[:6])
            cites = "\n".join(f"- {d.name} ({d.page_count}p)" for d in docs)
            answer += f"\n\n📎 **Files used:**\n{cites}"
            if re.search(r"(pdf\b.*(banao|make|generate|notes)|notes.*pdf)", instruction.lower()):
                if prog(TaskState.GENERATING, 85, "📄 PDF bana raha hoon..."):
                    return
                out = PROJECT_ROOT / "data" / "media" / f"notes_{chat_id}_{task_id}.pdf"
                generate_pdf(f"ROXI Notes — Task #{task_id}", answer, out)
                manager.update(task_id, TaskState.VALIDATING, 93, "PDF check...")
                # needle must come from CONTENT (first heading), never the instruction
                mhead = re.search(r"^#{1,4}\s+(.+)$", answer, re.M)
                needle = (mhead.group(1) if mhead else title_hint(answer))[:40]
                ok, report = validate_pdf(out, needle)
                if not ok:
                    raise RuntimeError(f"PDF validation: {report}")
                self._edit_progress(chat_id, mid, f"✅ Done! {report}\n📄 Sending PDF...")
                try:
                    self.client.send_document(chat_id, out, caption=f"📄 Notes (Task #{task_id})")
                finally:
                    out.unlink(missing_ok=True)
            manager.update(task_id, TaskState.COMPLETED, 100)
            self._edit_progress(chat_id, mid, f"✅ Task #{task_id} done!")
            self._send_long(chat_id, answer[:12000])
        except Exception as e:
            log.error("Study task #%d failed: %s", task_id, e)
            manager.update(task_id, TaskState.FAILED, detail=str(e)[:200])
            self._edit_progress(chat_id, mid, f"❌ Task #{task_id} fail.")
            if answer.strip():
                self.client.send(chat_id, "⚠️ PDF nahi ban paya, par notes ready hain 👇")
                self._send_long(chat_id, answer[:12000])
            else:
                self.client.send(chat_id, f"⚠️ Fail ho gaya: {e}\nBatao kya galat laga — logs me dekhta hoon. 🙏")

    # -- visual engine ------------------------------------------------------
    def _start_visual_task(self, chat_id: str, who: str, text: str,
                           ref_paths: list, notes_text: str = "") -> None:
        from app.visual import history as VH
        from app.visual import parse_request
        from app.visual.pipeline import PIXEL_INTENTS, continuation_subject
        last = VH.last_image(chat_id)
        spec = parse_request(text, has_ref=bool(last or ref_paths))
        # "version 2 more realistic" / "use previous..." → continue from last
        cont = continuation_subject(text, chat_id)
        if cont:
            spec.subject = cont
            if not ref_paths and last and spec.intent in PIXEL_INTENTS:
                ref_paths = [last]
        if spec.needs_ref:
            self.client.send(chat_id, "🖼️ Pehle photo bhejo, phir batao usme kya badalna hai. 🙂")
            return
        if not notes_text and spec.intent in ("DOCUMENT_TO_IMAGE", "DIAGRAM", "INFOGRAPHIC", "POSTER"):
            try:
                from app.documents.session import FileSession
                notes_text, _ = FileSession(chat_id).combined_text(max_chars=15000)
            except Exception as e:
                log.warning("Session read failed: %s", e)
            if not notes_text.strip():
                self.client.send(chat_id, "📂 Pehle notes/PDF bhejo, phir kaho image banao. 🙂")
                return
        task = manager.create(chat_id, f"Visual: {spec.intent} {spec.size_key}")
        mid = self._progress(chat_id, f"🎨 Task #{task.id}\n🧠 Request samajh raha hoon…")
        threading.Thread(target=self._run_visual_task,
                         args=(task.id, chat_id, spec, list(ref_paths), notes_text, mid),
                         daemon=True).start()

    def _run_visual_task(self, task_id: int, chat_id: str, spec, ref_paths: list,
                         notes_text: str, mid: int | None) -> None:
        from app.visual.pipeline import run_visual
        t = manager.get(task_id)
        try:
            manager.update(task_id, TaskState.PROCESSING, 25, "🧠 Plan ready, generating...")
            self._edit_progress(chat_id, mid,
                                f"🎨 Task #{task_id}\n🖼️ Generating ({spec.intent}, {spec.size_key})...\n{self._bar(40)} 40%")
            if t.cancel.is_set():
                return manager.update(task_id, TaskState.CANCELLED)
            outs, report = run_visual(spec, ref_paths, notes_text, chat_id)
            if t.cancel.is_set():
                return manager.update(task_id, TaskState.CANCELLED)
            self._edit_progress(chat_id, mid, f"🎨 Task #{task_id}\n✨ Refining + validating...\n{self._bar(80)} 80%")
            manager.update(task_id, TaskState.COMPLETED, 100)
            self._edit_progress(chat_id, mid, f"✅ Task #{task_id} done!")
            # text-exact sheets → document (pixel-perfect); art → album
            if spec.intent in ("DOCUMENT_TO_IMAGE", "DIAGRAM", "INFOGRAPHIC", "POSTER") and notes_text.strip():
                for o in outs:
                    self.client.send_document(chat_id, o, caption=f"📄 {spec.size_key} visual • Task #{task_id}")
            else:
                self.client.send_album(chat_id, [str(o) for o in outs],
                                       caption=f"🎨 Task #{task_id} • {spec.size_key}")
            self.client.send(chat_id, report)
        except RuntimeError as e:
            # honest refusal/explanation (not a crash)
            manager.update(task_id, TaskState.COMPLETED, 100)
            self._edit_progress(chat_id, mid, f"Task #{task_id} — note:")
            self.client.send(chat_id, str(e))
        except Exception as e:
            log.error("Visual task #%d failed: %s", task_id, e)
            manager.update(task_id, TaskState.FAILED, detail=str(e)[:200])
            self._edit_progress(chat_id, mid, f"❌ Task #{task_id} fail.")
            self.client.send(chat_id, f"⚠️ Image task fail: {e}\nDobara try karo ya alag style bolo. 🙏")

    # -- reminders -----------------------------------------------------------
    def _maybe_reminder(self, chat_id: str, text: str) -> bool:
        from app.remind import ReminderStore, parse_reminder
        if not re.search(r"\bremind me\b", text, re.IGNORECASE):
            return False
        res = parse_reminder(text)
        if not res["ok"]:
            self.client.send(chat_id, f"🤔 {res['error']}")
            return True
        store = ReminderStore()
        r = store.add(chat_id, res["label"], res["run_at"], res["repeat"])
        when = res["run_at"].strftime("%d %b, %I:%M %p")
        self.client.send(chat_id, f"⏰ Done! Yaad dilaunga: **{when}** ({res['repeat']})\n#{r.id} _{res['label'][:100]}_")
        return True

    def _reminder_loop(self) -> None:
        from app.remind import ReminderStore, now
        store = ReminderStore()
        while self.running:
            try:
                store.load()
                for r in store.due(now()):
                    try:
                        self.client.send(r.chat_id, f"⏰ **Reminder:** {r.text}")
                    except Exception as e:
                        log.error("Reminder send failed: %s", e)
                    store.fired(r)
            except Exception as e:
                log.error("Reminder loop error: %s", e)
            time.sleep(20)

    # -- commands -------------------------------------------------------------
    def _handle_command(self, chat_id: str, text: str, role: Role, frm: dict) -> bool:
        cmd = text.split()[0].lower().split("@")[0]
        arg = text[len(text.split()[0]):].strip()
        from app.documents.session import FileSession
        from app.remind import ReminderStore

        if cmd == "/start":
            self.client.send(chat_id, "Hi! 👋 Main ROXI hoon — likho, photo bhejo, PDF bhejo, link share karo, ya bolo 🎤. Files bhejkar kaho 'Unit 1 notes banao'. /help me sab commands! ✨")
            self.responder.clear(f"tg:{chat_id}")
            return True
        if cmd == "/help":
            self.client.send(chat_id,
                             "🤖 **ROXI commands**\n/clear — chat context bhoolo\n"
                             "/files — session files dekho\n/tasks — chal rahe tasks\n/cancel — latest task roko\n"
                             "/reminders — mere reminders\n/status — system haal\n/models — available models\n"
                             "/id — tumhari Telegram ID\n\n📄 PDFs bhejo → batao kya banana hai (notes/PYQ/PDF)\n"
                             "⏰ 'remind me in 10 minutes' bhi chalta hai!")
            return True
        if cmd == "/clear":
            self.responder.clear(f"tg:{chat_id}")
            FileSession(chat_id).clear()
            from app.visual import history as VH
            VH.clear(chat_id)
            self.client.send(chat_id, "Context + files + images cleared. Fresh start! 🧹✨")
            return True
        if cmd == "/id":
            self.client.send(chat_id, f"🆔 Tumhari Telegram ID: `{frm.get('id')}`\nUsername: @{frm.get('username') or '-'}")
            return True
        if cmd == "/files":
            self.client.send(chat_id, "📂 **Session files:**\n" + FileSession(chat_id).summary())
            return True
        if cmd == "/tasks":
            act = manager.active_for(chat_id)
            self.client.send(chat_id, "📋 **Active tasks:**\n" + ("\n".join(
                f"#{t.id} [{t.state.value}] {t.progress}% — {t.title}" for t in act) or "(koi nahi)"))
            return True
        if cmd == "/cancel":
            target = None
            if arg.isdigit():
                target = manager.get(int(arg))
            else:
                target = manager.latest_for(chat_id)
            if target and manager.cancel(target.id):
                self.client.send(chat_id, f"❌ Task #{target.id} cancelled.")
            else:
                self.client.send(chat_id, "Koi active task nahi hai. 🙂")
            return True
        if cmd == "/reminders":
            rs = ReminderStore().for_chat(chat_id)
            self.client.send(chat_id, "⏰ **Reminders:**\n" + ("\n".join(
                f"#{r.id} {r.when().strftime('%d %b %I:%M%p')} ({r.repeat}) — {r.text[:80]}" for r in rs) or "(koi nahi)"))
            return True
        if cmd == "/status":
            from app.models.ollama_provider import OllamaProvider
            ms = OllamaProvider().list_models()[:6]
            self.client.send(chat_id, f"🟢 ROXI online\nRole: {role.value}\nModels: {', '.join(ms) or '(ollama down?)'}\nActive tasks: {len(manager.active_for(chat_id))}")
            return True
        if cmd == "/models":
            from app.models.ollama_provider import OllamaProvider
            self.client.send(chat_id, "🧠 Models:\n" + "\n".join(f"- {m}" for m in OllamaProvider().list_models()[:12]))
            return True
        if cmd == "/users" and role == Role.OWNER:
            from app.core.config import PROJECT_ROOT as PR
            chats = [p.name for p in (PR / "data" / "sessions").iterdir() if p.is_dir()] if (PR / "data" / "sessions").exists() else []
            self.client.send(chat_id, f"👥 Known chats: {len(chats)}\n" + "\n".join(f"- {c}" for c in chats[:20]))
            return True
        if cmd.startswith("/") and role == Role.NORMAL and cmd in ("/users",):
            self.client.send(chat_id, "🔒 Owner-only command.")
            return True
        return False  # not a known command

    # -- main entry ------------------------------------------------------------
    def handle_update(self, update: dict) -> bool:
        """Process one update. Returns True if a reply was sent."""
        msg = update.get("message") or {}
        text = (msg.get("text") or "").strip()
        chat = msg.get("chat", {}) or {}
        chat_id = str(chat.get("id", ""))
        frm = msg.get("from", {}) or {}
        if not chat_id:
            return False
        if frm.get("is_bot"):
            return False  # never talk to other bots (loop guard)

        role, owner, who = self._role(frm)
        chat_label = chat.get("title") or chat.get("username") or chat_id

        if text.startswith("/"):
            return self._handle_command(chat_id, text, role, frm)

        allow = allowed_chats()
        if not owner and allow is not None and chat_id not in allow:
            log.warning("Ignoring Telegram chat %s (not in TELEGRAM_ALLOWED_CHATS)", chat_id)
            return False

        # 0) documents → session (owner/authorized only)
        if msg.get("document"):
            if not can_upload(role):
                self.client.send(chat_id, "🔒 Files sirf owner/authorized users bhej sakte hain. 🙂")
                return True
            return self._handle_document(msg, chat_id, who, role)
        # 1) voice notes → voice pipeline
        if msg.get("voice") or msg.get("audio"):
            log.info("Telegram voice note in %s from %s", chat_label, who)
            return bool(self._handle_voice(msg, chat_id, str(who), owner=owner))
        # 2) photos → vision pipeline
        if msg.get("photo"):
            log.info("Telegram photo in %s from %s", chat_label, who)
            return bool(self._handle_photo(msg, chat_id, str(who), owner=owner))
        # 3) video → analysis task
        if msg.get("video") or msg.get("video_note"):
            if not can_upload(role):
                self.client.send(chat_id, "🔒 Video analysis owner/authorized ke liye hai. 🙂")
                return True
            return self._handle_video(msg, chat_id, who, role)
        if not text:
            return False

        # 4) reminders ("remind me ...")
        if self._maybe_reminder(chat_id, text):
            return True

        # 5) visual requests ("A4 poster banao", "upscale this", "background hatao"...)
        from app.visual import is_visual_request
        if is_visual_request(text):
            from app.visual import history as VH
            last = VH.last_image(chat_id)
            self.client.send(chat_id, "🎨 Visual request samajh gaya… ⏳")
            self._start_visual_task(chat_id, who, text, [last] if last else [], "")
            return True

        # 6) study follow-up ("make notes", "pyq", "pdf banao", "research X"...)
        # Files optional: empty session → web research + model knowledge.
        from app.documents.session import FileSession
        if re.search(
                r"(notes|pyq|previous year|question|summary|summar|explain|important|formula|pdf\b|cheat|flashcard|unit|chapter|compare|analyze|analyse|table|research|study|prepare|padhao|sikhao|derive|derivation)",
                text.lower()):
            has_files = bool(FileSession(chat_id).files())
            self.client.send(chat_id, ("📚 Session files par kaam shuru… ⏳" if has_files
                                       else "📚 Files nahi mile — web research + knowledge se bana raha hoon… ⏳"))
            self._start_study_task(chat_id, who, role, text)
            return True

        # 6) typed links (pdf → session; youtube/spotify → metadata honesty)
        from app.integrations.linkfetch import attach_links, extract_urls
        from app.web import classify_url
        urls = extract_urls(text)
        if urls and can_upload(role):
            kind = classify_url(urls[0])
            if kind == "pdf":
                try:
                    from urllib.parse import urlparse
                    parsed = urlparse(urls[0])
                    host = (parsed.hostname or "").lower()
                    if parsed.scheme not in ("http", "https") or host in ("localhost", "127.0.0.1", "::1") or host.startswith("169.254."):
                        raise ValueError("Unsafe or local PDF URL rejected.")
                    import requests
                    r = requests.get(urls[0], timeout=60)
                    r.raise_for_status()
                    tmp = self._media_dir() / f"link_{chat_id}.pdf"
                    tmp.write_bytes(r.content)
                    stored = sess.add_file(tmp, urls[0].rsplit("/", 1)[-1][:60] or "link.pdf")
                    tmp.unlink(missing_ok=True)
                    self.client.send(chat_id, f"📄 PDF link se `{stored.name}` session me! Ab batao kya karu?\n\n{ASK_MENU}")
                except Exception as e:
                    self.client.send(chat_id, f"⚠️ PDF download nahi hui: {e}")
                return True
            if kind in ("youtube", "spotify"):
                self.client.send(chat_id,
                                 f"🎵 Ye {kind} link hai — metadata dekh sakta hoon, par download nahi kar sakta (platform rules/DRM). Link ka title/summary chahiye to bolo, kholkar batata hoon. 🙂")
                return True
        try:
            rich_text = attach_links(text)
        except Exception as e:
            log.error("Link attach failed: %s", e)
            rich_text = text
        log.info("Telegram message in %s from %s chars=%d", chat_label, who, len(text))
        answer = self.responder.reply(f"tg:{chat_id}", rich_text, who=str(who), owner=owner)
        self.client.send(chat_id, answer)
        return True

    def poll_once(self) -> int:
        updates = self.client.get_updates(offset=self.state.get("offset"), timeout=0, limit=20)
        sent = 0
        for u in _owner_first(updates):
            try:
                if self.handle_update(u):
                    sent += 1
            except TelegramError as e:
                log.error("Update handling failed: %s", e)
            self.state["offset"] = (u.get("update_id") or 0) + 1
        _save_state(self.state)
        return sent

    def serve_forever(self) -> None:
        try:
            me = self.client.me()
        except TelegramError as e:
            raise SystemExit(f"Telegram not ready: {e}")
        log.info("Telegram listener on: @%s (Ctrl+C to stop)", me.get("username"))
        print(f"ROXI is listening on Telegram as @{me.get('username')}. Ctrl+C to stop.")
        self.running = True
        self._reminder_thread = threading.Thread(target=self._reminder_loop, daemon=True)
        self._reminder_thread.start()
        while self.running:
            try:
                updates = self.client.get_updates(offset=self.state.get("offset"),
                                                  timeout=poll_timeout(), limit=20)
                for u in _owner_first(updates):
                    try:
                        # long work runs in background threads; quick replies inline
                        if self.handle_update(u):
                            print(f"Replied in chat {(u.get('message') or {}).get('chat', {}).get('id')}.")
                    except TelegramError as e:
                        log.error("Update handling failed: %s", e)
                    self.state["offset"] = (u.get("update_id") or 0) + 1
                _save_state(self.state)
            except TelegramError as e:
                log.error("Poll error: %s", e)
            except Exception as e:
                log.error("Unexpected poll error: %s", e)

    def stop(self) -> None:
        self.running = False
