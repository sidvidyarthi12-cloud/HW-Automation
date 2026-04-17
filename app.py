from __future__ import annotations

import json
from datetime import datetime, time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
import streamlit as st

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
DATA_FILE = DATA_DIR / "assignments.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
CREDENTIALS_DIR = BASE_DIR / "credentials"
GOOGLE_CREDS_FILE = CREDENTIALS_DIR / "google_client_secret.json"
GOOGLE_TOKEN_FILE = CREDENTIALS_DIR / "google_token.json"
GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/drive.metadata.readonly",
]
DEFAULT_SETTINGS: Dict[str, Any] = {
    "provider": "Built-in free helper",
    "gemini_api_key": "",
    "gemini_model": "gemini-2.5-flash",
    "ollama_model": "llama3.1",
    "saved_personal_instructions": "",
    "about_me_context": "",
    "instruction_presets": {},
    "gemini_profiles": {},
}


def ensure_storage() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CREDENTIALS_DIR.mkdir(parents=True, exist_ok=True)
    if not DATA_FILE.exists():
        DATA_FILE.write_text("[]", encoding="utf-8")
    if not SETTINGS_FILE.exists():
        SETTINGS_FILE.write_text(json.dumps(DEFAULT_SETTINGS, indent=2), encoding="utf-8")


@st.cache_data(show_spinner=False)
def read_assignments_cached(timestamp: float) -> List[Dict[str, Any]]:
    _ = timestamp
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def load_assignments() -> List[Dict[str, Any]]:
    ensure_storage()
    timestamp = DATA_FILE.stat().st_mtime if DATA_FILE.exists() else 0
    return read_assignments_cached(timestamp)


def save_assignments(items: List[Dict[str, Any]]) -> None:
    ensure_storage()
    DATA_FILE.write_text(json.dumps(items, indent=2), encoding="utf-8")
    read_assignments_cached.clear()


def normalize_settings(data: Any) -> Dict[str, Any]:
    settings = dict(DEFAULT_SETTINGS)
    if isinstance(data, dict):
        settings.update(data)
    if not isinstance(settings.get("instruction_presets"), dict):
        settings["instruction_presets"] = {}
    if not isinstance(settings.get("gemini_profiles"), dict):
        settings["gemini_profiles"] = {}
    return settings


def load_settings() -> Dict[str, Any]:
    ensure_storage()
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return normalize_settings(data)
    except Exception:
        return normalize_settings({})


def save_settings(settings: Dict[str, Any]) -> None:
    ensure_storage()
    SETTINGS_FILE.write_text(json.dumps(normalize_settings(settings), indent=2), encoding="utf-8")


def init_session_state(settings: Dict[str, Any]) -> None:
    defaults = {
        "provider_select": settings.get("provider", "Built-in free helper"),
        "gemini_api_key_input": settings.get("gemini_api_key", ""),
        "gemini_model_input": settings.get("gemini_model", "gemini-2.5-flash"),
        "ollama_model_input": settings.get("ollama_model", "llama3.1"),
        "my_instructions_input": settings.get("saved_personal_instructions", ""),
        "about_me_context_input": settings.get("about_me_context", ""),
        "instruction_preset_name_input": "",
        "gemini_profile_name_input": "",
        "selected_instruction_preset": "",
        "selected_api_profile": "",
        "last_loaded_instruction_preset": "",
        "last_loaded_api_profile": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value



def parse_links(raw_text: str) -> List[str]:
    return [line.strip() for line in raw_text.splitlines() if line.strip()]



def build_prompt(assignment: Dict[str, Any]) -> str:
    return f"""
You are helping with a school assignment.

Write the direct final writing response the student asked for.
Follow the teacher's assignment instructions, rubric, example, and the student's own instructions.
Use the student's background context only when it helps.
Respect the requested help type exactly:
- Writing response: write the direct response.
- Fill in the blank: fill in the missing words or sentences.
- Multiple choice: choose the best option.
- Hybrid: combine the selected modes.
Do not add headings, notes, summaries, explanations, bullet points, or checklists unless the instructions ask for them.
Return only the final writing response.

Student background context:
{assignment.get('about_me_context', '')}

Student instructions:
{assignment.get('my_instructions', '')}

Target word count:
{assignment.get('word_count', '')}

Assignment title: {assignment.get('title', '')}
Class: {assignment.get('course', '')}
Due date: {assignment.get('due_date', '')}
Requested help type: {assignment.get('help_type', 'Writing response')}

Assignment instructions:
{assignment.get('assignment_instructions', '')}

Rubric:
{assignment.get('rubric', '')}

Example:
{assignment.get('example', '')}

Other notes:
{assignment.get('other_info', '')}

Links:
{assignment.get('links', '')}
""".strip()



def offline_assistant(assignment: Dict[str, Any]) -> str:
    title = assignment.get("title") or "this assignment"
    my_instructions = assignment.get("my_instructions") or "clear and simple"
    assignment_instructions = (assignment.get("assignment_instructions") or "").strip()
    example = (assignment.get("example") or "").strip()

    if example:
        return example
    if assignment_instructions:
        short_text = assignment_instructions.replace("\n", " ").strip()
        if len(short_text) > 900:
            short_text = short_text[:900].rstrip() + "..."
        return short_text
    return f"Please write a response for {title} in a {my_instructions} way."



def call_ollama(prompt: str, model_name: str) -> str:
    try:
        response = requests.post(
            "http://localhost:11434/api/generate",
            json={"model": model_name, "prompt": prompt, "stream": False},
            timeout=120,
        )
        response.raise_for_status()
        payload = response.json()
        return payload.get("response", "Ollama responded, but no text was returned.").strip()
    except Exception as exc:
        return (
            "Could not reach Ollama. Make sure Ollama is installed and running, then try again.\n\n"
            f"Details: {exc}"
        )



def list_gemini_models(api_key: str) -> List[str]:
    if not api_key.strip():
        return []
    try:
        response = requests.get(
            f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key.strip()}",
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
        model_names: List[str] = []
        for item in data.get("models", []):
            methods = item.get("supportedGenerationMethods", [])
            if "generateContent" in methods:
                name = item.get("name", "").split("/")[-1]
                if name and name not in model_names:
                    model_names.append(name)
        return model_names
    except Exception:
        return []



def call_gemini(prompt: str, api_key: str, model_name: str) -> str:
    clean_key = api_key.strip()
    if not clean_key:
        return "Please add your Gemini API key in the sidebar and save or load a profile first."

    requested_model = model_name.strip().replace("models/", "") or "gemini-2.5-flash"
    candidate_models: List[str] = []
    for candidate in [
        requested_model,
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-2.0-flash",
        "gemini-2.0-flash-lite",
    ]:
        if candidate and candidate not in candidate_models:
            candidate_models.append(candidate)

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt}
                ]
            }
        ]
    }

    last_error = ""
    for candidate in candidate_models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{candidate}:generateContent?key={clean_key}"
        try:
            response = requests.post(url, json=payload, timeout=120)
            if response.ok:
                data = response.json()
                candidates = data.get("candidates", [])
                if not candidates:
                    return "Gemini returned no response."
                parts = candidates[0].get("content", {}).get("parts", [])
                text = "\n".join(part.get("text", "") for part in parts if part.get("text"))
                return text.strip() or "Gemini returned an empty response."

            try:
                error_message = response.json().get("error", {}).get("message", response.text)
            except Exception:
                error_message = response.text
            last_error = f"{candidate}: {error_message}"
            if response.status_code not in {400, 404}:
                break
        except Exception as exc:
            last_error = str(exc)

    available_models = list_gemini_models(clean_key)
    if available_models:
        retry_model = available_models[0]
        retry_url = f"https://generativelanguage.googleapis.com/v1beta/models/{retry_model}:generateContent?key={clean_key}"
        try:
            retry_response = requests.post(retry_url, json=payload, timeout=120)
            retry_response.raise_for_status()
            retry_data = retry_response.json()
            retry_candidates = retry_data.get("candidates", [])
            if retry_candidates:
                retry_parts = retry_candidates[0].get("content", {}).get("parts", [])
                retry_text = "\n".join(part.get("text", "") for part in retry_parts if part.get("text"))
                if retry_text.strip():
                    return retry_text.strip()
        except Exception:
            pass

        suggested = ", ".join(available_models[:8])
        return (
            "Gemini connected, but the saved model name was not available. "
            f"The app tried the available models and you can switch to one of these: {suggested}"
        )
    return f"Gemini request failed. Please check the key or model name. Details: {last_error}"



def generate_output(
    assignment: Dict[str, Any], provider: str, model_name: str, api_key: str
) -> str:
    prompt = build_prompt(assignment)
    if provider == "Ollama local":
        return call_ollama(prompt, model_name or "llama3.1")
    if provider == "Gemini API":
        return call_gemini(prompt, api_key, model_name or "gemini-2.5-flash")
    return offline_assistant(assignment)



def save_google_credentials(uploaded_file: Any) -> None:
    ensure_storage()
    GOOGLE_CREDS_FILE.write_bytes(uploaded_file.getbuffer())



def get_google_calendar_events(max_results: int = 10) -> Tuple[Optional[List[Dict[str, Any]]], Optional[str]]:
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except Exception:
        return None, "Google packages are not installed yet. Use the setup steps in the README and restart the app."

    if not GOOGLE_CREDS_FILE.exists():
        return None, "Upload your Google OAuth client JSON in this tab first."

    creds = None
    if GOOGLE_TOKEN_FILE.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(GOOGLE_TOKEN_FILE), GOOGLE_SCOPES)
        except Exception:
            creds = None

    try:
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(str(GOOGLE_CREDS_FILE), GOOGLE_SCOPES)
                creds = flow.run_local_server(port=8502)
            GOOGLE_TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")

        service = build("calendar", "v3", credentials=creds)
        now = datetime.utcnow().isoformat() + "Z"
        events_result = (
            service.events()
            .list(
                calendarId="primary",
                timeMin=now,
                maxResults=max_results,
                singleEvents=True,
                orderBy="startTime",
            )
            .execute()
        )
        return events_result.get("items", []), None
    except Exception as exc:
        return None, f"Google Calendar connection failed: {exc}"



def render_links(raw_links: str) -> None:
    links = parse_links(raw_links)
    if not links:
        st.write("No links saved for this assignment yet.")
        return
    for link in links:
        st.markdown(f"- [{link}]({link})")



def render_answer_card(item: Dict[str, Any], area_key: str) -> None:
    title = item.get("title") or "Untitled assignment"
    course = item.get("course") or "Unknown class"
    due = item.get("due_date") or "Not set"
    my_instructions = item.get("my_instructions") or "Not set"
    help_type = item.get("help_type") or "Writing response"

    st.markdown(f"## Homework Support for {title}")
    st.write(f"Class: {course}")
    st.write(f"Due: {due}")
    st.write(f"Requested style: {my_instructions}")
    st.write(f"Help type: {help_type}")
    st.text_area("Writing response", value=item.get("generated_output", ""), height=300, key=area_key)


ensure_storage()
settings = load_settings()

st.set_page_config(page_title="Homework Automation Hub", layout="wide")
init_session_state(settings)
assignments = load_assignments()

st.title("Homework Automation Hub")

with st.sidebar:
    with st.expander("Instruction presets", expanded=False):
        saved_instruction_presets = sorted(settings.get("instruction_presets", {}).keys())
        current_selected_preset = st.session_state.get("selected_instruction_preset", "")
        if current_selected_preset and current_selected_preset not in saved_instruction_presets:
            st.session_state.pop("selected_instruction_preset", None)
        selected_preset = st.selectbox(
            "Saved instruction presets",
            [""] + saved_instruction_presets,
            key="selected_instruction_preset",
        )
        if selected_preset:
            preset_text = settings.get("instruction_presets", {}).get(selected_preset, "")
            if st.session_state.get("last_loaded_instruction_preset") != selected_preset:
                st.session_state["my_instructions_input"] = preset_text
                st.session_state["instruction_preset_name_input"] = selected_preset
                st.session_state["last_loaded_instruction_preset"] = selected_preset
        else:
            st.session_state["last_loaded_instruction_preset"] = ""

        st.text_input("Preset name", key="instruction_preset_name_input", placeholder="Health journal style")
        preset_col1, preset_col2 = st.columns(2)
        if preset_col1.button("Save preset", key="save_instruction_preset_button"):
            preset_name = st.session_state.get("instruction_preset_name_input", "").strip()
            preset_text = st.session_state.get("my_instructions_input", "").strip()
            if preset_name and preset_text:
                settings.setdefault("instruction_presets", {})[preset_name] = preset_text
                settings["saved_personal_instructions"] = preset_text
                save_settings(settings)
                st.success("Instruction preset saved.")
            else:
                st.warning("Add a preset name and some instructions first.")
        if preset_col2.button("Delete preset", key="delete_preset_button"):
            preset_to_delete = st.session_state.get("selected_instruction_preset", "")
            if preset_to_delete:
                settings.setdefault("instruction_presets", {}).pop(preset_to_delete, None)
                save_settings(settings)
                st.success("Instruction preset deleted.")
                st.rerun()

    with st.expander("AI settings", expanded=False):
        provider_options = ["Built-in free helper", "Ollama local", "Gemini API"]
        if st.session_state.get("provider_select") not in provider_options:
            st.session_state["provider_select"] = "Built-in free helper"
        provider = st.selectbox("Choose a helper", provider_options, key="provider_select")

        if provider == "Ollama local":
            st.text_input("Ollama model", key="ollama_model_input")
            if st.button("Save Ollama settings", key="save_ollama_button"):
                settings["provider"] = provider
                settings["ollama_model"] = st.session_state.get("ollama_model_input", "").strip() or "llama3.1"
                save_settings(settings)
                st.success("Ollama settings saved.")
        elif provider == "Gemini API":
            saved_api_profiles = sorted(settings.get("gemini_profiles", {}).keys())
            current_selected_profile = st.session_state.get("selected_api_profile", "")
            if current_selected_profile and current_selected_profile not in saved_api_profiles:
                st.session_state.pop("selected_api_profile", None)
            selected_profile = st.selectbox(
                "Saved AI presets",
                [""] + saved_api_profiles,
                key="selected_api_profile",
            )
            if selected_profile:
                profile_data = settings.get("gemini_profiles", {}).get(selected_profile, {})
                if st.session_state.get("last_loaded_api_profile") != selected_profile:
                    st.session_state["gemini_profile_name_input"] = selected_profile
                    st.session_state["gemini_api_key_input"] = profile_data.get("api_key", "")
                    st.session_state["gemini_model_input"] = profile_data.get("model", "gemini-2.5-flash")
                    st.session_state["last_loaded_api_profile"] = selected_profile
            else:
                st.session_state["last_loaded_api_profile"] = ""

            st.text_input("Save current AI preset as", key="gemini_profile_name_input", placeholder="My main Gemini key")
            st.text_input("Gemini API key", type="password", key="gemini_api_key_input")
            recommended_models = [
                "gemini-2.5-flash",
                "gemini-2.5-pro",
                "gemini-2.0-flash",
                "gemini-2.0-flash-lite",
            ]
            chosen_quick_model = st.selectbox(
                "Quick model choices",
                recommended_models,
                index=recommended_models.index("gemini-2.5-flash"),
                key="gemini_quick_model_select",
            )
            if st.button("Use selected model", key="use_selected_model_button"):
                st.session_state["gemini_model_input"] = chosen_quick_model
                st.rerun()
            st.text_input("Gemini model", key="gemini_model_input", help="You can type any supported Gemini model name.")

            api_col1, api_col2, api_col3 = st.columns(3)
            if api_col1.button("Save AI preset", key="save_gemini_profile_button"):
                profile_name = st.session_state.get("gemini_profile_name_input", "").strip() or "Default Gemini"
                settings["provider"] = provider
                settings["gemini_api_key"] = st.session_state.get("gemini_api_key_input", "").strip()
                settings["gemini_model"] = st.session_state.get("gemini_model_input", "").strip() or "gemini-2.5-flash"
                settings.setdefault("gemini_profiles", {})[profile_name] = {
                    "api_key": settings["gemini_api_key"],
                    "model": settings["gemini_model"],
                }
                save_settings(settings)
                st.success("AI preset saved.")
            if api_col2.button("Delete AI preset", key="delete_api_profile_button"):
                profile_name = st.session_state.get("selected_api_profile", "")
                if profile_name:
                    settings.setdefault("gemini_profiles", {}).pop(profile_name, None)
                    save_settings(settings)
                    st.success("AI preset deleted.")
                    st.rerun()
            if api_col3.button("Test Gemini", key="test_gemini_button"):
                available_models = list_gemini_models(st.session_state.get("gemini_api_key_input", ""))
                if available_models:
                    st.success("Gemini is reachable.")
                    st.caption("Available models: " + ", ".join(available_models[:8]))
                else:
                    st.warning("Could not list Gemini models. Check the key and make sure the API is enabled.")
        else:
            st.info("This mode works right away and costs nothing.")
            if st.button("Save helper preference", key="save_helper_preference_button"):
                settings["provider"] = provider
                save_settings(settings)
                st.success("Helper preference saved.")

    with st.expander("About me / context", expanded=False):
        st.text_area(
            "Things the AI should know about you",
            key="about_me_context_input",
            height=120,
            placeholder="My grade level, the way I write, my interests, my reading level...",
        )
        if st.button("Save my context", key="save_context_button"):
            settings["about_me_context"] = st.session_state.get("about_me_context_input", "").strip()
            save_settings(settings)
            st.success("Your context was saved.")

provider = st.session_state.get("provider_select", "Built-in free helper")
api_key = st.session_state.get("gemini_api_key_input", "").strip()
model_name = st.session_state.get("gemini_model_input", "").strip() or settings.get("gemini_model", "gemini-2.5-flash")
ollama_model = st.session_state.get("ollama_model_input", "").strip() or settings.get("ollama_model", "llama3.1")
my_default = st.session_state.get("my_instructions_input", settings.get("saved_personal_instructions", ""))
about_me_context = st.session_state.get("about_me_context_input", settings.get("about_me_context", ""))

tab1, tab2, tab3, tab4 = st.tabs([
    "Writing Response",
    "Saved Work",
    "Calendar + Integrations",
    "Profiles + Setup",
])

with tab1:
    st.subheader("Create your writing response")

    with st.form("assignment_form"):
        title = st.text_input("Title")
        course = st.text_input("Class subject")
        help_type = st.selectbox(
            "What kind of help do you need?",
            ["Writing response", "Fill in the blank", "Multiple choice", "Hybrid"],
            index=0,
        )
        hybrid_modes: List[str] = []
        if help_type == "Hybrid":
            hybrid_modes = st.multiselect(
                "Choose 2 help types for hybrid",
                ["Writing response", "Fill in the blank", "Multiple choice"],
                default=["Writing response", "Multiple choice"],
                max_selections=2,
            )

        word_count_choice = st.selectbox(
            "Word count",
            ["No preference", "50 words", "100 words", "150 words", "200 words", "250 words", "250+ words"],
            index=0,
        )
        custom_word_count = ""
        if word_count_choice == "250+ words":
            custom_word_count = st.text_input(
                "Custom word count range",
                placeholder="Example: 300-400 words",
            )

        st.text_area(
            "My instructions",
            key="my_instructions_input",
            height=120,
            placeholder="Write like a 9th grader, simple words, one short paragraph...",
        )
        assignment_instructions = st.text_area("Assignment instructions", height=170)

        with st.expander("Advanced options", expanded=False):
            use_due_date = st.checkbox("Add due date and time", value=False)
            due_date_value = None
            due_time_value = None
            if use_due_date:
                due_col1, due_col2 = st.columns(2)
                due_date_value = due_col1.date_input("Due date")
                due_time_value = due_col2.time_input("Due time", value=time(23, 59))
            rubric = st.text_area("Rubric", height=120)
            example = st.text_area("Example or model response", height=120)
            links = st.text_area(
                "Google Docs, Slides, Drive, or other links",
                height=90,
                placeholder="Paste one link per line",
            )
            other_info = st.text_area("Other notes", height=90)

        submitted = st.form_submit_button("Generate writing response")

    if submitted:
        due_date = ""
        if use_due_date and due_date_value and due_time_value:
            due_date = datetime.combine(due_date_value, due_time_value).strftime("%B %d, %Y at %I:%M %p")

        word_count = ""
        if word_count_choice == "250+ words":
            word_count = custom_word_count.strip()
        elif word_count_choice != "No preference":
            word_count = word_count_choice

        final_help_type = help_type
        if help_type == "Hybrid":
            if len(hybrid_modes) != 2:
                st.warning("Please choose exactly 2 help types for hybrid mode.")
                final_help_type = ""
            else:
                final_help_type = f"Hybrid: {hybrid_modes[0]} + {hybrid_modes[1]}"

        if final_help_type and not any([
            title.strip(),
            assignment_instructions.strip(),
            rubric.strip(),
            other_info.strip(),
            example.strip(),
        ]):
            st.warning("Please add at least a title, assignment instructions, rubric, example, or another note.")
        elif final_help_type:
            record = {
                "id": str(int(datetime.now().timestamp() * 1000)),
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "title": title.strip(),
                "course": course.strip(),
                "due_date": due_date,
                "word_count": word_count,
                "help_type": final_help_type,
                "my_instructions": st.session_state.get("my_instructions_input", my_default).strip(),
                "about_me_context": about_me_context.strip(),
                "assignment_instructions": assignment_instructions.strip(),
                "rubric": rubric.strip(),
                "example": example.strip(),
                "links": links.strip(),
                "other_info": other_info.strip(),
            }
            chosen_model = ollama_model if provider == "Ollama local" else model_name
            output = generate_output(record, provider, chosen_model, api_key)
            record["generated_output"] = output
            assignments.insert(0, record)
            save_assignments(assignments)
            st.success("Your writing response was generated and saved.")
            render_answer_card(record, area_key=f"answer_current_{record['id']}")
            st.download_button(
                label="Download writing response",
                data=output,
                file_name="homework_writing_response.txt",
                mime="text/plain",
            )

with tab2:
    st.subheader("Saved writing responses")
    if not assignments:
        st.info("No saved writing responses right now.")
    else:
        labels = []
        for item in assignments:
            title_text = item.get("title") or "Untitled assignment"
            course_text = item.get("course") or "No class"
            labels.append(f"{title_text} — {course_text} — {item.get('created_at', '')}")

        selected_label = st.selectbox("Choose a saved item", labels, key="saved_assignment_select")
        selected_index = labels.index(selected_label)
        selected = assignments[selected_index]

        action_col1, action_col2 = st.columns(2)
        if action_col1.button("Delete selected writing response", key="delete_selected_assignment_button"):
            assignments = [item for item in assignments if item.get("id") != selected.get("id")]
            save_assignments(assignments)
            st.success("Saved writing response deleted.")
            st.rerun()
        if action_col2.button("Delete all saved writing responses", key="delete_all_assignments_button"):
            save_assignments([])
            st.success("All saved writing responses deleted.")
            st.rerun()

        render_answer_card(selected, area_key=f"answer_saved_{selected.get('id', selected_index)}")

        with st.expander("Show the details you entered"):
            st.write("Assignment instructions:")
            st.write(selected.get("assignment_instructions") or "None")
            st.write("My instructions:")
            st.write(selected.get("my_instructions") or "None")
            st.write("About me context:")
            st.write(selected.get("about_me_context") or "None")
            st.write("Rubric:")
            st.write(selected.get("rubric") or "None")
            st.write("Example:")
            st.write(selected.get("example") or "None")
            st.write("Other notes:")
            st.write(selected.get("other_info") or "None")
            st.write("Links:")
            render_links(selected.get("links", ""))

with tab3:
    st.subheader("Google Calendar and file links")
    st.write("This lets you connect your Google account to read upcoming calendar events.")

    uploaded = st.file_uploader("Upload your Google OAuth client JSON", type=["json"])
    if uploaded is not None:
        save_google_credentials(uploaded)
        st.success("Google credentials file saved successfully.")

    max_results = st.slider("How many upcoming events should be loaded?", 1, 25, 10)
    if st.button("Connect Google Calendar", key="connect_calendar_button"):
        with st.spinner("Connecting to Google Calendar..."):
            events, error = get_google_calendar_events(max_results=max_results)
        if error:
            st.error(error)
        else:
            if not events:
                st.info("No upcoming events were found.")
            for event in events:
                start = event.get("start", {}).get("dateTime") or event.get("start", {}).get("date")
                title_text = event.get("summary", "Untitled event")
                description = event.get("description", "")
                st.markdown(f"**{title_text}**")
                st.write(f"When: {start}")
                if description:
                    st.write(description)
                st.divider()

    st.markdown("### Schoology note")
    st.info(
        "Schoology access depends on your school's settings. If API access is blocked, you can still paste the assignment details into this app."
    )

with tab4:
    st.subheader("Profiles and quick setup")
    st.write("Use the sidebar to save your context, instruction presets, and API profiles for one-click reuse.")

    st.markdown("### What this now supports")
    st.markdown(
        """
- saved personal context about you
- multiple saved instruction presets
- multiple saved Gemini API profiles
- one-click preset loading into the form
- direct writing response output with the short homework header
        """
    )

    st.markdown("### Free model note")
    st.write(
        "The free Gemini models are usually good for school writing responses, rewrites, and summaries. The best default for your key right now is gemini-2.5-flash."
    )
