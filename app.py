import base64
import hashlib
import logging
import re
from datetime import datetime, timedelta
from html import escape
from pathlib import Path

import streamlit as st

from authentication.auth_service import authenticate, register
from config import settings
from database import db
from gemini import answer_stream
from i18n import LANGUAGES, language_name, normalize_language, t
from services.pdf_processor import extract_pdf
from drone_show import render_drone_show

LOG=logging.getLogger(__name__)
st.set_page_config(page_title="EduSolve AI",page_icon="E",layout="wide",initial_sidebar_state="expanded")
db.init_db()
settings.UPLOAD_DIR.mkdir(parents=True,exist_ok=True)

SUBJECTS=["python","java","dbms","sql","ds","os","networks","ai","ml","se"]
SUBJECT_ALIASES={
    "Python Programming":"python","Java Programming":"java","DBMS":"dbms","SQL":"sql",
    "Data Structures":"ds","Operating Systems":"os","Computer Networks":"networks",
    "Artificial Intelligence":"ai","Machine Learning":"ml","Software Engineering":"se",
}
PAGE_KEYS={"dashboard":"nav.dashboard","tutor":"nav.tutor","subjects":"nav.subjects","materials":"nav.materials","history":"nav.history","settings":"nav.settings"}

for key,value in {"user":None,"page":"dashboard","conversation_id":None,"language":"en","theme":"dark","model":settings.GEMINI_MODEL,"subject":"general","auth_mode":"signin","prefs_loaded":False,"intro_seen":False}.items():
    st.session_state.setdefault(key,value)

def current_language():
    return normalize_language(st.session_state.get("language","en"))

def local_number(value,language=None):
    language=normalize_language(language or current_language())
    digits={"kn":"೦೧೨೩೪೫೬೭೮೯","hi":"०१२३४५६७८९"}.get(language)
    return str(value).translate(str.maketrans("0123456789",digits)) if digits else str(value)

def local_date(value,language=None):
    try: formatted=datetime.fromisoformat(str(value)).strftime("%d-%m-%Y")
    except (TypeError,ValueError): return str(value)
    return local_number(formatted,language)

def inject_design_tokens():
    css=Path(__file__).parent.joinpath("assets/style.css").read_text(encoding="utf-8")
    theme=st.session_state.get("theme","dark")
    lang=current_language()
    st.html(f"<div class='edu-theme' data-theme='{escape(theme)}' data-language='{escape(lang)}'></div><style>{css}</style>")

def page_header(kicker,title,subtitle=None):
    desc=f"<p>{escape(str(subtitle))}</p>" if subtitle else ""
    st.markdown(f"<div class='page-head'><div class='eyebrow'>{escape(t(kicker,current_language()))}</div><h1>{escape(str(title))}</h1>{desc}</div>",unsafe_allow_html=True)

def set_preferences(**values):
    uid=st.session_state.user["user_id"]
    db.update_preferences(uid,**values)
    for key,value in values.items(): st.session_state[key]=value

def _reset_user_widgets():
    for key in ("sidebar_language","settings_language","theme_choice","model_choice","subject_selector","history_search"):
        st.session_state.pop(key,None)

def persist_language(widget_key):
    code=switch_language(st.session_state[widget_key])
    set_preferences(language=code)
    # Keep both selectors aligned before Streamlit instantiates either widget.
    st.session_state["sidebar_language"]=LANGUAGES[code]
    st.session_state["settings_language"]=LANGUAGES[code]

def persist_theme(widget_key):
    set_preferences(theme=switch_theme(st.session_state[widget_key]))

def persist_model(widget_key):
    set_preferences(model=st.session_state[widget_key])

def switch_language(label):
    return {name:code for code,name in LANGUAGES.items()}[label]

def switch_theme(label):
    return {t("settings.dark",current_language()):"dark",t("settings.light",current_language()):"light"}[label]

def subject_label(subject_id,language=None):
    return t("subject."+subject_id,language or current_language()) if subject_id in SUBJECTS else t("subject.general",language or current_language())

def subject_id(value):
    if value in SUBJECTS or value=="general": return value
    return SUBJECT_ALIASES.get(value,"general")

def start_chat(subject="general",prompt=None):
    st.session_state.subject=subject_id(subject)
    st.session_state.conversation_id=None
    st.session_state.page="tutor"
    if prompt: st.session_state.pending_prompt=prompt

def _ai_error_key(exc):
    message=str(exc).lower()
    if "cannot reach gemini" in message or "connection" in message or "network" in message: return "error.ai_network"
    if "unavailable for this api key" in message or "model" in message and "unavailable" in message: return "error.ai_model"
    if "api key" in message or "gemini rejected" in message: return "error.ai_key"
    if "quota" in message or "429" in message: return "error.ai_quota"
    if "temporarily unavailable" in message: return "error.ai_service"
    if "api key to .env" in message: return "tutor.no_key"
    return "error.ai"

def ask(prompt):
    if not prompt or not prompt.strip(): return False
    uid=st.session_state.user["user_id"]
    cid=st.session_state.conversation_id
    if not cid or not db.get_conversation(cid,uid):
        cid=None; history=[]
    else: history=list(db.list_messages(cid,uid))
    history.append({"role":"user","content":prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant",avatar=":material/auto_awesome:"):
        typing=st.empty()
        typing.markdown(f"<div class='typing-indicator' role='status' aria-label='{escape(t('tutor.thinking',current_language()))}'><i></i><i></i><i></i></div>",unsafe_allow_html=True)
        try:
            response=st.write_stream(answer_stream(history,subject_label(st.session_state.subject),current_language(),model=st.session_state.model))
        except Exception as exc:
            LOG.exception("Tutor request failed")
            typing.empty()
            st.error(t(_ai_error_key(exc),current_language()))
            return False
        typing.empty()
    if cid is None:
        cid=db.new_conversation(uid,st.session_state.subject,current_language())
        st.session_state.conversation_id=cid
    db.add_message(cid,uid,"user",prompt)
    db.add_message(cid,uid,"assistant",response)
    return True

def render_copy_button(message_id,content):
    encoded=base64.b64encode(content.encode("utf-8")).decode("ascii")
    label=escape(t("tutor.copy",current_language()))
    copied=escape(t("tutor.copied",current_language()))
    st.html(
        f"<button class='copy-answer' aria-label='{label}' title='{label}' "
        f"onclick=\"navigator.clipboard.writeText(new TextDecoder().decode(Uint8Array.from(atob('{encoded}'),c=>c.charCodeAt(0)))).then(()=>this.textContent='{copied}')\">"
        f"<span>⧉</span> {label}</button>",
        unsafe_allow_javascript=True,
    )

def render_auth():
    lang=current_language()
    with st.container(horizontal=True,horizontal_alignment="right"):
        picked=st.segmented_control(t("language",lang),options=list(LANGUAGES.values()),default=LANGUAGES[lang],key="auth_language",label_visibility="collapsed")
    if picked and switch_language(picked)!=lang:
        st.session_state.language=switch_language(picked); st.rerun()
    lang=current_language()
    left,right=st.columns([1.02,0.98],gap="large")
    with left:
        st.markdown(
            f"<section class='auth-hero'><div class='brand-mark large'><span>✳</span></div>"
            f"<div class='eyebrow'>{escape(t('auth.eyebrow',lang))}</div>"
            f"<h1>{escape(t('auth.title',lang))}</h1><p>{escape(t('auth.subtitle',lang))}</p>"
            f"<div class='auth-note'><span class='spark'>✦</span>{escape(t('auth.note',lang))}</div>"
            "<div class='orb orb-one'></div><div class='orb orb-two'></div><div class='star-orbit'>✳</div></section>",
            unsafe_allow_html=True,
        )
    with right:
        mode=st.session_state.auth_mode
        st.markdown(f"<div class='auth-form'><div class='eyebrow'>EDUSOLVE AI</div><h2>{escape(t('auth.signup' if mode=='signup' else 'auth.signin',lang))}</h2><p>{escape(t('auth.signup_sub' if mode=='signup' else 'auth.signin_sub',lang))}</p></div>",unsafe_allow_html=True)
        if mode=="signup":
            with st.form("signup_form",border=False):
                name=st.text_input(t("auth.name",lang),placeholder=t("auth.name_hint",lang),key="signup_name")
                email=st.text_input(t("auth.email",lang),placeholder=t("auth.email_hint",lang),key="signup_email")
                password=st.text_input(t("auth.password",lang),type="password",help=t("auth.password_hint",lang),key="signup_password")
                confirm=st.text_input(t("auth.confirm_password",lang),type="password",key="signup_confirm")
                submit=st.form_submit_button(t("auth.submit_signup",lang),width="stretch",type="primary")
            if submit:
                if password!=confirm: st.error(t("auth.password_mismatch",lang))
                else:
                    success,result=register(name,email,password)
                    if success:
                        row=db.get_user_by_email(email)
                        if row and current_language()!=row["language"]:
                            db.update_preferences(row["user_id"],language=current_language())
                            row=db.get_user_by_email(email)
                        _reset_user_widgets()
                        st.session_state.user={"user_id":row["user_id"],"name":row["name"],"email":row["email"],"language":row["language"],"theme":row["theme"],"model":row["model"]}
                        st.session_state.language=normalize_language(row["language"]); st.session_state.theme=row["theme"]; st.session_state.model=row["model"]; st.session_state.prefs_loaded=True
                        st.session_state.page="dashboard"; st.rerun()
                    else: st.error(t("auth.error."+result,lang))
            if st.button(t("auth.switch_signin",lang),width="stretch",type="tertiary",key="to_signin"):
                st.session_state.auth_mode="signin"; st.rerun()
        else:
            with st.form("signin_form",border=False):
                email=st.text_input(t("auth.email",lang),placeholder=t("auth.email_hint",lang),key="signin_email")
                password=st.text_input(t("auth.password",lang),type="password",key="signin_password")
                submit=st.form_submit_button(t("auth.submit_signin",lang),width="stretch",type="primary")
            if submit:
                user=authenticate(email,password)
                if user:
                    _reset_user_widgets()
                    st.session_state.user=user; st.session_state.language=normalize_language(user["language"]); st.session_state.theme=user["theme"]; st.session_state.model=user["model"] or settings.GEMINI_MODEL; st.session_state.prefs_loaded=True; st.session_state.page="dashboard"; st.rerun()
                else: st.error(t("auth.error.login",lang))
            if st.button(t("auth.switch_signup",lang),width="stretch",type="tertiary",key="to_signup"):
                st.session_state.auth_mode="signup"; st.rerun()

def render_sidebar():
    user=st.session_state.user; lang=current_language()
    with st.sidebar:
        st.markdown(f"<div class='side-brand'><div class='brand-mark'><span>✳</span></div><div><b>EduSolve</b><small>{escape(t('brand.subtitle',lang))}</small></div></div>",unsafe_allow_html=True)
        st.markdown(f"<div class='side-label'>{escape(t('workspace',lang))}</div>",unsafe_allow_html=True)
        for page,key,icon in [("dashboard","nav.dashboard","dashboard"),("tutor","nav.tutor","auto_awesome"),("subjects","nav.subjects","grid_view"),("materials","nav.materials","menu_book"),("history","nav.history","history"),("settings","nav.settings","settings")]:
            if st.button(t(key,lang),key="nav_"+page,width="stretch",type="primary" if st.session_state.page==page else "tertiary",icon=f":material/{icon}:"):
                st.session_state.page=page; st.rerun()
        st.markdown(f"<div class='side-label language-label'>{escape(t('language',lang))}</div>",unsafe_allow_html=True)
        st.segmented_control(t("language",lang),options=list(LANGUAGES.values()),default=LANGUAGES[lang],key="sidebar_language",label_visibility="collapsed",width="stretch",on_change=persist_language,args=("sidebar_language",))
        st.markdown(f"<div class='sidebar-spacer'></div><div class='profile-chip'><div class='avatar'>{escape(user['name'][:1].upper())}</div><div><b>{escape(user['name'])}</b><small>{escape(user['email'])}</small></div></div>",unsafe_allow_html=True)
        if st.button(t("sign_out",lang),width="stretch",type="tertiary",icon=":material/logout:",key="sign_out"):
            _reset_user_widgets(); st.session_state.user=None; st.session_state.conversation_id=None; st.session_state.prefs_loaded=False; st.rerun()

def render_dashboard():
    lang=current_language(); hour=datetime.now().hour
    greeting="greeting.morning" if hour<12 else "greeting.afternoon" if hour<18 else "greeting.evening"
    first_name=st.session_state.user["name"].split()[0]
    page_header("dashboard.kicker",f"{t(greeting,lang)}, {first_name}.",t("dashboard.subtitle",lang))
    stats=db.stats(st.session_state.user["user_id"]); activity=db.learning_activity(st.session_state.user["user_id"])
    cols=st.columns(4)
    metrics=[("metric.questions",local_number(stats["questions"],lang),"forum"),("metric.subjects",local_number(stats["subjects"],lang),"auto_stories"),("metric.documents",local_number(stats["documents"],lang),"description"),("metric.conversations",local_number(stats["conversations"],lang),"chat_bubble")]
    for col,(label,value,icon) in zip(cols,metrics):
        col.markdown(f"<div class='metric-card'><span class='metric-icon'>{icon}</span><b>{value}</b><small>{escape(t(label,lang))}</small></div>",unsafe_allow_html=True)
    today=activity["today"]; goal=activity["goal"]; pct=min(today/goal,1)
    quote_index=(datetime.now().timetuple().tm_yday-1)%5+1
    st.markdown(f"<div class='dashboard-ribbon'><div class='streak-card'><span class='ribbon-icon'>✦</span><div><small>{escape(t('dashboard.streak',lang))}</small><strong>{local_number(activity['streak'],lang)}</strong></div></div><div class='goal-card'><div class='goal-ring' style='--goal:{pct*100:.0f}%'><span>{local_number(min(today,goal),lang)}/{local_number(goal,lang)}</span></div><div><small>{escape(t('dashboard.goal',lang))}</small><strong>{local_number(today,lang)} {escape(t('dashboard.goal_done',lang))}</strong></div></div><div class='quote-card'><span>“</span><p>{escape(t(f'quote.{quote_index}',lang))}</p></div></div>",unsafe_allow_html=True)
    recent=db.list_conversations(st.session_state.user["user_id"],1)
    st.markdown(f"<div class='section-heading'><div><div class='eyebrow'>{escape(t('dashboard.continue',lang))}</div><h2>{escape(t('dashboard.quick',lang))}</h2></div></div>",unsafe_allow_html=True)
    if recent:
        conv=recent[0]; subject=subject_id(conv["subject"])
        st.markdown(f"<div class='continue-card'><span class='feature-orb'>✳</span><div><small>{escape(subject_label(subject,lang))}</small><h3>{escape(conv['title'])}</h3><p>{escape((conv['last_message'] or '')[:130])}</p></div></div>",unsafe_allow_html=True)
        if st.button(t("action.continue",lang),key="continue_learning",type="primary",icon=":material/arrow_forward:"):
            st.session_state.conversation_id=conv["conversation_id"]; st.session_state.subject=subject; st.session_state.page="tutor"; st.rerun()
    else:
        st.markdown(f"<div class='continue-card empty-card'><span class='feature-orb'>✳</span><div><h3>{escape(t('dashboard.continue',lang))}</h3><p>{escape(t('dashboard.continue_empty',lang))}</p></div></div>",unsafe_allow_html=True)
        if st.button(t("action.start",lang),key="start_learning",type="primary",icon=":material/auto_awesome:"): start_chat(); st.rerun()
    col_a,col_b=st.columns([1.15,0.85],gap="large")
    with col_a:
        st.markdown(f"<div class='section-heading'><div><div class='eyebrow'>{escape(t('dashboard.recent_subjects',lang))}</div><h2>{escape(t('subject.title',lang))}</h2></div></div>",unsafe_allow_html=True)
        counts=db.subject_counts(st.session_state.user["user_id"])
        recents=list(counts.items())[:3]
        if recents:
            cs=st.columns(min(3,len(recents)))
            for col,(slug,count) in zip(cs,recents):
                slug=subject_id(slug)
                with col:
                    st.markdown(f"<div class='subject-mini'><span>✳</span><b>{escape(subject_label(slug,lang))}</b><small>{local_number(count,lang)} {escape(t('subject.progress',lang))}</small></div>",unsafe_allow_html=True)
                    if st.button(t("action.open",lang),key="dash_subject_"+slug,width="stretch"):
                        start_chat(slug); st.rerun()
        else: st.caption(t("dashboard.continue_empty",lang))
    with col_b:
        st.markdown(f"<div class='section-heading'><div><div class='eyebrow'>{escape(t('dashboard.try',lang))}</div><h2>{escape(t('dashboard.quick',lang))}</h2></div></div>",unsafe_allow_html=True)
        for key in ("suggest.recursion","suggest.joins","suggest.ram"):
            question=t(key,lang)
            if st.button(question,key="dashboard_"+key,width="stretch"):
                start_chat("general",question); st.rerun()

def render_tutor():
    lang=current_language(); uid=st.session_state.user["user_id"]
    cid=st.session_state.conversation_id
    conv=db.get_conversation(cid,uid) if cid else None
    page_header("tutor.kicker",conv["title"] if conv else t("tutor.title",lang),t("tutor.subtitle",lang))
    row=st.columns([0.72,0.28],vertical_alignment="bottom")
    subject=st.session_state.subject if st.session_state.subject in SUBJECTS+["general"] else "general"
    with row[0]:
        options=["general"]+SUBJECTS
        subject=st.selectbox(t("tutor.subject",lang),options,index=options.index(subject),format_func=lambda slug: t("tutor.general",lang) if slug=="general" else subject_label(slug,lang),key="subject_selector")
        st.session_state.subject=subject
    with row[1]:
        if st.button(t("action.new_chat",lang),key="new_tutor_chat",width="stretch",icon=":material/edit_square:"):
            start_chat(subject); st.rerun()
    messages=db.list_messages(cid,uid) if cid and db.get_conversation(cid,uid) else []
    if not messages:
        st.markdown(f"<div class='chat-empty'><div class='empty-orb'>✳</div><h2>{escape(t('tutor.empty_title',lang))}</h2><p>{escape(t('tutor.empty_sub',lang))}</p></div>",unsafe_allow_html=True)
        prompts=[t(k,lang) for k in ("suggest.recursion","suggest.joins","suggest.ram","suggest.lists")]
        cols=st.columns(2)
        for index,question in enumerate(prompts):
            if cols[index%2].button(question,key=f"tutor_suggestion_{subject}_{index}",width="stretch") and ask(question): st.rerun()
    else:
        for message in messages:
            with st.chat_message(message["role"],avatar=":material/auto_awesome:" if message["role"]=="assistant" else None):
                st.markdown(message["content"])
                if message["role"]=="assistant":
                    render_copy_button(message["message_id"],message["content"])
                    follow=st.columns(3)
                    quick=[("tutor.simpler","prompt.simpler"),("tutor.example","prompt.example"),("tutor.quiz","prompt.quiz")]
                    for col,(label,prompt_key) in zip(follow,quick):
                        if col.button(t(label,lang),key=f"follow_{message['message_id']}_{prompt_key}",width="stretch"):
                            if ask(t(prompt_key,lang)): st.rerun()
    prompt=st.chat_input(t("tutor.input",lang),key="tutor_input")
    if st.session_state.get("pending_prompt"):
        prompt=st.session_state.pop("pending_prompt")
    if prompt and ask(prompt): st.rerun()

def render_subjects():
    lang=current_language(); uid=st.session_state.user["user_id"]; counts=db.subject_counts(uid)
    page_header("subject.kicker",t("subject.title",lang),t("subject.subtitle",lang))
    for row in range(0,len(SUBJECTS),2):
        cols=st.columns(2)
        for col,slug in zip(cols,SUBJECTS[row:row+2]):
            count=counts.get(slug,counts.get(next((old for old,new in SUBJECT_ALIASES.items() if new==slug),""),0))
            with col:
                st.markdown(f"<div class='subject-card subject-{slug}'><div class='subject-icon'>✳</div><div class='subject-card-body'><h3>{escape(subject_label(slug,lang))}</h3><p>{escape(t('subject.'+slug+'_desc',lang))}</p><div class='progress-label'><span>{local_number(count,lang)} {escape(t('subject.progress',lang))}</span><b>{local_number(min(count*10,100),lang)}%</b></div></div></div>",unsafe_allow_html=True)
                st.progress(min(count/10,1),text=None)
                if st.button(t("action.explore",lang),key="explore_"+slug,width="stretch",icon=":material/arrow_forward:"):
                    start_chat(slug); st.rerun()

def render_materials():
    lang=current_language(); uid=st.session_state.user["user_id"]
    page_header("materials.kicker",t("materials.title",lang),t("materials.subtitle",lang))
    upload=st.file_uploader(t("materials.upload",lang),type=["pdf"],max_upload_size=settings.MAX_UPLOAD_MB,help=t("materials.upload_hint",lang,size=settings.MAX_UPLOAD_MB),key="study_upload")
    if upload and st.button(t("action.process",lang),key="process_pdf",type="primary",icon=":material/auto_awesome:"):
        data=upload.getvalue()
        if len(data)>settings.MAX_UPLOAD_MB*1024*1024: st.error(t("materials.too_large",lang,size=settings.MAX_UPLOAD_MB))
        else:
            digest=hashlib.sha256(data).hexdigest()
            if any(doc["document_hash"]==digest for doc in db.list_documents(uid)): st.info(t("materials.duplicate",lang))
            else:
                try:
                    pages=extract_pdf(data)
                    safe=re.sub(r"[^\w.-]","_",Path(upload.name).name)[:100]
                    dest=settings.UPLOAD_DIR/str(uid)/(digest[:12]+"_"+safe); dest.parent.mkdir(parents=True,exist_ok=True); dest.write_bytes(data)
                    from rag.vector_store import index_document
                    if db.add_document(uid,upload.name,str(dest),digest):
                        did=next(doc["document_id"] for doc in db.list_documents(uid) if doc["document_hash"]==digest)
                        try:
                            with st.spinner(t("materials.uploading",lang)): index_document(uid,did,pages)
                        except Exception:
                            db.delete_document(did,uid); dest.unlink(missing_ok=True); raise
                        st.success(t("materials.ready",lang,name=upload.name,pages=len(pages)))
                except ValueError:
                    st.error(t("materials.invalid",lang))
                except Exception:
                    LOG.exception("PDF processing failed")
                    st.error(t("materials.process_error",lang))
    controls=st.columns([0.72,0.28],vertical_alignment="bottom")
    with controls[0]: search=st.text_input(t("materials.search",lang),placeholder=t("materials.search",lang),key="materials_search",label_visibility="collapsed")
    with controls[1]: st.selectbox(t("materials.filter",lang),[t("materials.all",lang),t("materials.pdf",lang)],key="materials_filter",label_visibility="collapsed")
    docs=db.list_documents(uid)
    docs=[doc for doc in docs if search.casefold() in doc["filename"].casefold()]
    st.markdown(f"<div class='section-heading'><div><div class='eyebrow'>{escape(t('materials.library',lang))}</div><h2>{local_number(len(docs),lang)}</h2></div></div>",unsafe_allow_html=True)
    if not docs: st.info(t("materials.empty",lang))
    for doc in docs:
        with st.container(border=True):
            a,b,c=st.columns([0.63,0.19,0.18],vertical_alignment="center")
            a.markdown(f"<div class='document-row'><div class='pdf-icon'>PDF</div><div><b>{escape(doc['filename'])}</b><small>{escape(local_date(doc['uploaded_at'],lang))}</small></div></div>",unsafe_allow_html=True)
            if b.button(t("action.ask",lang),key=f"askdoc_{doc['document_id']}",width="stretch"):
                st.session_state.active_doc=doc["document_id"]
            if c.button(t("action.remove",lang),key=f"deldoc_{doc['document_id']}",width="stretch"):
                st.session_state.confirm_remove_doc=doc["document_id"]
    if st.session_state.get("confirm_remove_doc"):
        did=st.session_state.confirm_remove_doc
        @st.dialog(t("materials.remove_confirm",lang))
        def confirm_remove():
            x,y=st.columns(2)
            if x.button(t("action.delete",lang),key="confirm_remove_yes",type="primary"):
                doc=next((d for d in db.list_documents(uid) if d["document_id"]==did),None)
                try:
                    from rag.vector_store import remove_document
                    remove_document(uid,did)
                except Exception: LOG.exception("Vector index cleanup failed")
                if db.delete_document(did,uid) and doc:
                    try: Path(doc["file_path"]).unlink(missing_ok=True)
                    except OSError: LOG.exception("Uploaded file cleanup failed")
                st.session_state.active_doc=None; st.session_state.confirm_remove_doc=None; st.rerun()
            if y.button(t("action.cancel",lang),key="confirm_remove_no"):
                st.session_state.confirm_remove_doc=None; st.rerun()
        confirm_remove()
    active=next((doc for doc in db.list_documents(uid) if doc["document_id"]==st.session_state.get("active_doc")),None)
    if active:
        st.markdown(f"### {escape(t('materials.ask_title',lang,name=active['filename']))}")
        question=st.chat_input(t("materials.question",lang),key="pdf_question")
        if question:
            try:
                from rag.vector_store import search
                context=search(uid,active["document_id"],question)
                if not context: st.info(t("materials.not_found",lang))
                else:
                    typing=st.empty()
                    typing.markdown(f"<div class='typing-indicator' role='status' aria-label='{escape(t('tutor.thinking',lang))}'><i></i><i></i><i></i></div>",unsafe_allow_html=True)
                    response=st.write_stream(answer_stream([{"role":"user","content":question}],active["filename"],lang,context,model=st.session_state.model))
                    typing.empty()
                    with st.chat_message("user"): st.markdown(question)
                    with st.chat_message("assistant",avatar=":material/auto_awesome:"): st.markdown(response)
            except Exception:
                LOG.exception("Document question failed")
                st.error(t("materials.search_error",lang))

def render_history():
    lang=current_language(); uid=st.session_state.user["user_id"]
    page_header("history.kicker",t("history.title",lang),t("history.subtitle",lang))
    c1,c2=st.columns([0.72,0.28],vertical_alignment="bottom")
    with c1: query=st.text_input(t("history.search",lang),placeholder=t("history.search",lang),key="history_search",label_visibility="collapsed")
    with c2:
        if st.button(t("action.new_chat",lang),key="history_new",width="stretch",icon=":material/edit_square:"):
            start_chat(); st.rerun()
    convs=db.list_conversations(uid)
    convs=[conv for conv in convs if query.casefold() in (conv["title"]+" "+conv["subject"]).casefold()]
    today=datetime.now().date(); yesterday=today-timedelta(days=1)
    groups={"today":[],"yesterday":[],"earlier":[]}
    for conv in convs:
        try: day=datetime.strptime(conv["updated_at"],"%Y-%m-%d %H:%M:%S").date()
        except (TypeError,ValueError): day=today
        group="today" if day==today else "yesterday" if day==yesterday else "earlier"
        groups[group].append(conv)
    if not convs: st.info(t("history.empty",lang))
    for group in ("today","yesterday","earlier"):
        if not groups[group]: continue
        st.markdown(f"<div class='timeline-label'>{escape(t('history.'+group,lang))}</div>",unsafe_allow_html=True)
        for conv in groups[group]:
            with st.container(border=True):
                a,b,c=st.columns([0.6,0.23,0.17],vertical_alignment="center")
                a.markdown(f"<div class='history-row'><span class='timeline-dot'></span><div><b>{escape(conv['title'])}</b><small>{escape(subject_label(subject_id(conv['subject']),lang))} · {escape(local_date(conv['updated_at'],lang))}</small></div></div>",unsafe_allow_html=True)
                if b.button(t("action.continue",lang),key=f"continue_{conv['conversation_id']}",width="stretch"):
                    st.session_state.conversation_id=conv["conversation_id"]; st.session_state.subject=subject_id(conv["subject"]); st.session_state.page="tutor"; st.rerun()
                if c.button(t("action.delete",lang),key=f"delete_{conv['conversation_id']}",width="stretch"):
                    st.session_state.confirm_delete_conv=conv["conversation_id"]
    if st.session_state.get("confirm_delete_conv"):
        cid=st.session_state.confirm_delete_conv
        @st.dialog(t("history.delete_title",lang))
        def confirm_delete():
            st.write(t("history.delete_body",lang))
            x,y=st.columns(2)
            if x.button(t("action.delete",lang),key="confirm_delete_yes",type="primary"):
                db.delete_conversation(cid,uid)
                if st.session_state.conversation_id==cid: st.session_state.conversation_id=None
                st.session_state.confirm_delete_conv=None; st.rerun()
            if y.button(t("action.cancel",lang),key="confirm_delete_no"):
                st.session_state.confirm_delete_conv=None; st.rerun()
        confirm_delete()

def render_settings():
    lang=current_language()
    page_header("settings.kicker",t("settings.title",lang),t("settings.subtitle",lang))
    profile,preferences=st.columns([0.78,1.22],gap="large")
    with profile:
        st.markdown(f"<div class='section-heading'><div><div class='eyebrow'>{escape(t('settings.profile',lang))}</div></div></div>",unsafe_allow_html=True)
        st.markdown(f"<div class='profile-card'><div class='avatar avatar-large'>{escape(st.session_state.user['name'][:1].upper())}</div><div><h3>{escape(st.session_state.user['name'])}</h3><p>{escape(st.session_state.user['email'])}</p></div></div>",unsafe_allow_html=True)
    with preferences:
        st.markdown(f"<div class='section-heading'><div><div class='eyebrow'>{escape(t('settings.appearance',lang))}</div><h2>{escape(t('settings.theme',lang))}</h2></div></div>",unsafe_allow_html=True)
        theme_labels=[t("settings.dark",lang),t("settings.light",lang)]
        theme_label=theme_labels[0] if st.session_state.theme=="dark" else theme_labels[1]
        st.segmented_control(t("settings.theme",lang),options=theme_labels,default=theme_label,key="theme_choice",label_visibility="collapsed",on_change=persist_theme,args=("theme_choice",))
        st.markdown(f"<div class='section-heading'><div><div class='eyebrow'>{escape(t('language',lang))}</div></div></div>",unsafe_allow_html=True)
        st.segmented_control(t("language",lang),options=list(LANGUAGES.values()),default=LANGUAGES[lang],key="settings_language",label_visibility="collapsed",width="stretch",on_change=persist_language,args=("settings_language",))
        st.caption(t("settings.language_help",lang))
        st.markdown(f"<div class='section-heading'><div><div class='eyebrow'>{escape(t('settings.ai',lang))}</div><h2>{escape(t('settings.model',lang))}</h2></div></div>",unsafe_allow_html=True)
        model_options=list(dict.fromkeys([st.session_state.model,settings.GEMINI_MODEL,"gemini-3.5-flash-lite","gemini-3.5-flash"]))
        st.selectbox(t("settings.model",lang),model_options,key="model_choice",label_visibility="collapsed",on_change=persist_model,args=("model_choice",))

if st.session_state.user and not st.session_state.prefs_loaded:
    saved=db.get_user_by_id(st.session_state.user["user_id"])
    if saved:
        st.session_state.language=normalize_language(saved["language"])
        st.session_state.theme=saved["theme"] if saved["theme"] in ("dark","light") else "dark"
        st.session_state.model=saved["model"] or settings.GEMINI_MODEL
    st.session_state.prefs_loaded=True

inject_design_tokens()
if not st.session_state.user:
    if not st.session_state.intro_seen:
        st.html("""<style>
        [data-testid="stHeader"], [data-testid="stToolbar"], footer { display:none !important; }
        .stApp, [data-testid="stAppViewContainer"], section.main, section.main > div { overflow:hidden !important; }
        section.main .block-container { max-width:none !important; padding:0 !important; margin:0 !important; }
        .st-key-edusolve_drone_show { position:fixed !important; inset:0 !important; z-index:999999 !important; width:100vw !important; height:100vh !important; padding:0 !important; margin:0 !important; }
        .st-key-edusolve_drone_show iframe { width:100vw !important; height:100vh !important; }
        </style>""")
        intro_result = render_drone_show()
        if intro_result.finished:
            st.session_state.intro_seen = True
            st.rerun()
        st.stop()
    render_auth(); st.stop()

render_sidebar()
page=st.session_state.page
if page=="dashboard": render_dashboard()
elif page=="tutor": render_tutor()
elif page=="subjects": render_subjects()
elif page=="materials": render_materials()
elif page=="history": render_history()
elif page=="settings": render_settings()
