"""Gemini-powered tutoring service shared by the app and its smoke check."""

from google import genai
from google.genai.errors import APIError
from google.genai import types

from config.settings import GEMINI_API_KEY, GEMINI_MODEL
from i18n import language_name


def _request(messages, subject, language, document_context, model):
    if not GEMINI_API_KEY:
        raise RuntimeError("Add your Gemini API key to .env to enable the AI tutor.")

    system = (
        "You are EduSolve AI, a patient, accurate academic tutor. Answer the exact "
        "question first, then explain the idea in clear, ordered steps. Use simple "
        "language, define unfamiliar terms, and include a concrete example when it "
        "helps. For calculations, show the method and check the result; state any "
        "assumptions. For code, give a working example when useful and explain the "
        "important lines. If a question is ambiguous, ask one focused clarification. "
        "Do not invent facts or document content. Avoid greeting, filler, and a "
        "generic follow-up question. Match the length to the question, usually a "
        "concise answer with enough detail to teach the concept. "
        f"The selected subject is {subject}. Respond fully in {language_name(language)}, "
        "keeping technical terms and code in English where helpful."
    )
    if document_context is not None:
        system += (
            " Answer only using the supplied study document context. If the answer "
            "is absent, say that the document does not provide it. Cite page numbers "
            "from the context when present.\n\nDocument context:\n"
            + document_context
        )

    contents = [
        types.Content(
            role="user" if message["role"] == "user" else "model",
            parts=[types.Part(text=message["content"])],
        )
        for message in messages
    ]
    config = types.GenerateContentConfig(system_instruction=system, temperature=0.35)
    return contents, config, model or GEMINI_MODEL


def _friendly_error(exc, selected_model):
    if isinstance(exc, RuntimeError):
        return exc
    if isinstance(exc, APIError):
        if exc.code == 404:
            message = (
                f"Gemini model '{selected_model}' is unavailable for this API key. "
                "Set GEMINI_MODEL to a model enabled in Google AI Studio."
            )
        elif exc.code in (401, 403):
            message = "Google rejected this API key. Check GEMINI_API_KEY in .env."
        elif exc.code == 429:
            message = "Gemini's request quota is exhausted. Check the API quota and try again later."
        elif exc.code >= 500:
            message = "Gemini is temporarily unavailable. Please try again shortly."
        else:
            message = f"Gemini rejected the request (HTTP {exc.code}). Check the model and request settings."
        return RuntimeError(message)
    error_type = type(exc).__name__.lower()
    error_text = str(exc).lower()
    if any(term in error_type for term in ("connect", "timeout", "network")) or any(
        term in error_text for term in ("connection", "timed out", "network")
    ):
        return RuntimeError(
            "EduSolve AI cannot reach Gemini. Check your internet connection or firewall settings."
        )
    return RuntimeError("The AI tutor could not complete this request. Please try again.")


def answer_stream(messages, subject="General", language="en", document_context=None, model=None):
    """Yield Gemini response text as it arrives, for Streamlit's write_stream."""
    contents, config, selected_model = _request(messages, subject, language, document_context, model)
    try:
        with genai.Client(api_key=GEMINI_API_KEY) as client:
            chunks = client.models.generate_content_stream(
                model=selected_model, contents=contents, config=config
            )
            received_text = False
            for chunk in chunks:
                if chunk.text:
                    received_text = True
                    yield chunk.text
            if not received_text:
                raise RuntimeError("The AI returned an empty response. Please try again.")
    except RuntimeError:
        raise
    except Exception as exc:
        raise _friendly_error(exc, selected_model) from exc


def answer(messages, subject="General", language="en", document_context=None, model=None):
    """Return a complete response for smoke checks and non-streaming callers."""
    return "".join(answer_stream(messages, subject, language, document_context, model))
