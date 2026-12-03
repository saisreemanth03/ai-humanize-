import os
import json
import asyncio
from pathlib import Path
from urllib.parse import quote
from dotenv import load_dotenv
from fastapi import FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from app.schemas import (
    HumanizeRequest,
    HumanizeResponse,
    AnalyzeRequest,
    RoboticAnalysis,
    YouTubeExtractRequest,
    MediaExtractResponse,
    ChatLinkExtractRequest,
    ChatLinkExtractResponse,
    SignUpRequest,
    SignInRequest,
    UserProfile,
    AuthResponse,
    SetPasswordRequest,
)
from app.services.auth_db import (
    init_db,
    is_postgres_enabled,
    register_user,
    authenticate_user,
    get_user_by_token,
    revoke_token,
    record_user_activity,
    create_oauth_state,
    consume_oauth_state,
    upsert_oauth_user,
    set_user_password,
    delete_user_account,
)
from app.services.oauth_providers import (
    OAUTH_PROVIDERS,
    get_provider_statuses,
    build_authorize_url,
    exchange_code_and_fetch_profile,
    get_callback_url,
    get_frontend_origin,
)
from app.services.humanizer import humanize, correct_missing_entities, humanize_stream
from app.services.validator import validate, deterministic_validation_fallback
from app.services.document_extractor import extract_document, MAX_TEXT_CHARS
from app.services.media_extractor import extract_media_file, extract_youtube, MAX_MEDIA_BYTES
from app.services.chat_link_extractor import extract_chat_link
from app.utils.entity_checks import extract_entities, compare_entities, detailed_entity_audit
from app.utils.robotic_detector import analyze_robotic_language

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
init_db()
app = FastAPI(title="HumanizeAI API", version="2.0.0")
origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin, "http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000", "http://127.0.0.1:3000", "*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(ValueError)
async def value_error(_, exc):
    return __import__("fastapi").responses.JSONResponse(status_code=422, content={"detail": str(exc)})

@app.get("/")
def root():
    has_key = bool(os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
    return {
        "name": "HumanizeAI API",
        "status": "ok",
        "ai_configured": has_key,
        "database": "postgresql" if is_postgres_enabled() else "sqlite",
        "track": "Problem Track 02 - Natural Language Refinement",
    }

@app.get("/health")
def health():
    return {"status": "ok"}


def _extract_bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


@app.post("/auth/signup", response_model=AuthResponse)
@app.post("/api/auth/signup", response_model=AuthResponse)
def auth_signup(req: SignUpRequest):
    try:
        return register_user(
            full_name=req.full_name,
            email=req.email,
            password=req.password,
            username=req.username,
            remember_me=req.remember_me,
        )
    except ValueError as e:
        msg = str(e)
        status_code = 409 if ("already exists" in msg.lower() or "already taken" in msg.lower()) else 422
        raise HTTPException(status_code=status_code, detail=msg)


@app.post("/auth/login", response_model=AuthResponse)
@app.post("/api/auth/login", response_model=AuthResponse)
def auth_login(req: SignInRequest):
    try:
        auth_result = authenticate_user(
            identifier=req.identifier,
            password=req.password,
            remember_me=req.remember_me,
        )
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))
    if not auth_result:
        raise HTTPException(status_code=401, detail="Invalid email/username or password.")
    return auth_result


@app.get("/auth/me", response_model=UserProfile)
@app.get("/api/auth/me", response_model=UserProfile)
def auth_me(authorization: str | None = Header(default=None)):
    token = _extract_bearer_token(authorization)
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated or session expired.")
    return user


@app.post("/auth/logout")
@app.post("/api/auth/logout")
def auth_logout(authorization: str | None = Header(default=None)):
    token = _extract_bearer_token(authorization)
    revoke_token(token)
    return {"status": "ok"}


@app.post("/auth/set-password", response_model=UserProfile)
@app.post("/api/auth/set-password", response_model=UserProfile)
def auth_set_password(req: SetPasswordRequest, authorization: str | None = Header(default=None)):
    token = _extract_bearer_token(authorization)
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated or session expired.")
    try:
        return set_user_password(
            user_id=user["id"],
            new_password=req.new_password,
            current_password=req.current_password,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/auth/account")
@app.delete("/api/auth/account")
def auth_delete_account(authorization: str | None = Header(default=None)):
    token = _extract_bearer_token(authorization)
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated or session expired.")
    delete_user_account(user["id"])
    return {"status": "ok"}


@app.get("/auth/oauth/providers")
@app.get("/api/auth/oauth/providers")
def oauth_providers(request: Request):
    return {"providers": get_provider_statuses(request)}


@app.get("/auth/oauth/{provider}/start")
@app.get("/api/auth/oauth/{provider}/start")
def oauth_start(
    provider: str,
    request: Request,
    remember_me: bool = True,
    frontend_origin: str | None = None,
):
    key = provider.strip().lower()
    if key not in OAUTH_PROVIDERS:
        raise HTTPException(status_code=404, detail=f"Unsupported OAuth provider: {provider}")
    resolved_frontend = get_frontend_origin(frontend_origin, request)
    callback_url = get_callback_url(key, request)
    state = create_oauth_state(key, remember_me=remember_me, frontend_origin=resolved_frontend)
    try:
        authorize_url = build_authorize_url(key, state, callback_url=callback_url)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    return RedirectResponse(url=authorize_url, status_code=302)


@app.get("/auth/oauth/{provider}/callback")
@app.get("/api/auth/oauth/{provider}/callback")
async def oauth_callback(
    provider: str,
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
):
    key = provider.strip().lower()
    frontend = get_frontend_origin(None, request)

    if key not in OAUTH_PROVIDERS:
        return RedirectResponse(
            url=f"{frontend}/oauth/callback?error={quote('Unsupported OAuth provider.')}",
            status_code=302,
        )

    consumed = consume_oauth_state(state or "", key)
    if consumed is None:
        if error:
            msg = error_description or f"{OAUTH_PROVIDERS[key]['label']} sign-in was cancelled or denied."
            return RedirectResponse(url=f"{frontend}/oauth/callback?error={quote(msg)}", status_code=302)
        return RedirectResponse(
            url=f"{frontend}/oauth/callback?error={quote('Invalid or expired OAuth session state. Please try again.')}",
            status_code=302,
        )

    remember_me, stored_frontend = consumed
    frontend = get_frontend_origin(stored_frontend, request)

    if error:
        msg = error_description or f"{OAUTH_PROVIDERS[key]['label']} sign-in was cancelled or denied."
        return RedirectResponse(url=f"{frontend}/oauth/callback?error={quote(msg)}", status_code=302)

    if not code:
        return RedirectResponse(
            url=f"{frontend}/oauth/callback?error={quote('Missing authorization code from provider.')}",
            status_code=302,
        )

    try:
        callback_url = get_callback_url(key, request)
        profile = await exchange_code_and_fetch_profile(key, code, callback_url=callback_url)
        auth_payload = upsert_oauth_user(
            provider=key,
            provider_user_id=profile["provider_user_id"],
            email=profile["email"],
            full_name=profile["full_name"],
            remember_me=remember_me,
        )
        return RedirectResponse(
            url=f"{frontend}/oauth/callback#token={quote(auth_payload['token'])}&remember_me={'1' if remember_me else '0'}",
            status_code=302,
        )
    except Exception as e:
        return RedirectResponse(
            url=f"{frontend}/oauth/callback?error={quote(str(e) or 'Social login failed.')}",
            status_code=302,
        )

@app.post("/analyze-robotic")
@app.post("/api/analyze-robotic")
def analyze_robotic(req: AnalyzeRequest):
    """Analyze text for robotic phrasing clichés and sentence regularity."""
    text = req.text.strip()
    if not text:
        return RoboticAnalysis().dict()
    return analyze_robotic_language(text)

@app.post("/extract-document")
@app.post("/api/extract-document")
async def extract(file: UploadFile = File(...)):
    data = await file.read(5 * 1024 * 1024 + 1)
    try:
        return extract_document(file.filename or "upload", data)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

@app.post("/extract-media")
@app.post("/api/extract-media")
async def extract_media(file: UploadFile = File(...)):
    data = await file.read(MAX_MEDIA_BYTES + 1)
    if len(data) > MAX_MEDIA_BYTES:
        raise HTTPException(status_code=413, detail="The media file exceeds the 25 MB upload limit.")
    try:
        return extract_media_file(file.filename or "media", data)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

@app.post("/extract-youtube")
@app.post("/api/extract-youtube")
def extract_yt(req: YouTubeExtractRequest):
    try:
        return extract_youtube(req.url)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

@app.post("/fetch-ai-link", response_model=ChatLinkExtractResponse)
@app.post("/fetch-chat-link", response_model=ChatLinkExtractResponse)
@app.post("/api/fetch-ai-link", response_model=ChatLinkExtractResponse)
@app.post("/api/fetch-chat-link", response_model=ChatLinkExtractResponse)
async def fetch_chat_link(req: ChatLinkExtractRequest):
    try:
        return await extract_chat_link(req.url)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch chat link: {str(e)}")

from collections import OrderedDict

# In-memory LRU cache for instant humanization results on repeated queries
_HUMANIZE_CACHE = OrderedDict()
_CACHE_MAX_SIZE = 256

def _get_from_cache(key):
    if key in _HUMANIZE_CACHE:
        val = _HUMANIZE_CACHE.pop(key)
        _HUMANIZE_CACHE[key] = val
        return val
    return None

def _put_in_cache(key, val):
    if key in _HUMANIZE_CACHE:
        _HUMANIZE_CACHE.pop(key)
    elif len(_HUMANIZE_CACHE) >= _CACHE_MAX_SIZE:
        _HUMANIZE_CACHE.popitem(last=False)
    _HUMANIZE_CACHE[key] = val

@app.post("/humanize")
@app.post("/api/humanize")
def process(req: HumanizeRequest, authorization: str | None = Header(default=None)):
    text = req.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Enter some text before humanizing.")
    if len(text) > MAX_TEXT_CHARS:
        raise HTTPException(status_code=413, detail="Text is limited to 20,000 characters.")

    cache_key = (text, req.context, req.tone, req.minimal_rewrite, req.provider, req.model)
    if not req.api_key:
        cached = _get_from_cache(cache_key)
        if cached:
            return cached

    # 1. Ultra-Fast Generation Pass: Refine robotic text into natural human voice in a single pass
    try:
        result = humanize(
            text,
            req.context,
            req.tone,
            req.minimal_rewrite,
            api_key=req.api_key,
            provider=req.provider,
            model_override=req.model
        )
    except RuntimeError:
        from app.utils.heuristic_humanizer import heuristic_humanize
        result = heuristic_humanize(text, req.context, req.tone, req.minimal_rewrite)
    except Exception as e:
        from openai import APITimeoutError, AuthenticationError, RateLimitError
        from app.utils.heuristic_humanizer import heuristic_humanize

        if isinstance(e, (TimeoutError, APITimeoutError)):
            result = heuristic_humanize(text, req.context, req.tone, req.minimal_rewrite)
            result.setdefault("warnings", []).append(
                "Upstream AI request timed out. Content was refined instantly using the local natural language engine."
            )
        elif isinstance(e, AuthenticationError):
            if req.api_key:
                raise HTTPException(status_code=401, detail="Invalid AI API Key provided. Please verify your custom key.")
            result = heuristic_humanize(text, req.context, req.tone, req.minimal_rewrite)
            result.setdefault("warnings", []).append(
                "Upstream AI authentication failed. Content was refined using the local natural language engine."
            )
        elif isinstance(e, RateLimitError):
            if req.api_key:
                raise HTTPException(status_code=429, detail="Your custom API key quota or rate limit was reached.")
            result = heuristic_humanize(text, req.context, req.tone, req.minimal_rewrite)
            result.setdefault("warnings", []).append(
                "Upstream AI quota reached. Content was refined using the local natural language engine."
            )
        else:
            result = heuristic_humanize(text, req.context, req.tone, req.minimal_rewrite)

    # 2. Strict Entity & Terminology Guardrail: High-speed verification of entity preservation
    entity_audit = detailed_entity_audit(text, result["humanized_text"])

    # 3. Robotic Language Analysis & Cliché Elimination (<1ms local engine)
    robotic_report = analyze_robotic_language(text, result["humanized_text"])
    if not result.get("robotic_signals"):
        result["robotic_signals"] = robotic_report.get("eliminated_cliches", [])

    # 4. Warnings and Entity Checks
    raw_warnings = list(result.get("warnings", [])) + compare_entities(text, result["humanized_text"])
    result["extracted_entities"] = extract_entities(text)

    # 5. Verification Pass: Meaning Preservation & Verification Pipeline
    try:
        validation = validate(
            text,
            result["humanized_text"],
            api_key=req.api_key,
            provider=req.provider,
            model_override=req.model,
            missing_entities=entity_audit.get("missing_entities", [])
        )
        meaning = {k: validation[k] for k in ("meaning_status", "meaning_explanation", "changed_facts", "added_claims", "omitted_claims", "review_warnings")}
        factuality = {k: validation[k] for k in ("factuality_status", "factuality_explanation", "changed_facts", "added_claims", "omitted_claims", "review_warnings")}
        raw_warnings.extend(validation.get("review_warnings", []))
    except Exception:
        fallback = deterministic_validation_fallback(text, result["humanized_text"], entity_audit["missing_entities"])
        meaning = {k: fallback[k] for k in ("meaning_status", "meaning_explanation", "changed_facts", "added_claims", "omitted_claims", "review_warnings")}
        factuality = {k: fallback[k] for k in ("factuality_status", "factuality_explanation", "changed_facts", "added_claims", "omitted_claims", "review_warnings")}
        validation = fallback
        raw_warnings.append("Independent validation could not run. Review important details yourself.")

    if raw_warnings:
        if meaning["meaning_status"] == "Passed":
            meaning["meaning_status"] = "Review recommended"
        if factuality["factuality_status"] == "Passed":
            factuality["factuality_status"] = "Review recommended"

    all_warnings = list(raw_warnings)
    all_warnings.append("Automated checks can miss errors and do not verify claims against external sources. Review important content.")

    # Calculate Problem Track 02 verification pipeline metrics
    meaning_preserved = bool(validation.get("meaning_preserved", True) and entity_audit["is_100_percent_preserved"])
    unsupported_claims_detected = bool(validation.get("unsupported_claims_detected", False) or bool(validation.get("added_claims", [])))
    
    factuality_conf = int(validation.get("factuality_confidence", 98))
    if not entity_audit["is_100_percent_preserved"]:
        factuality_conf = min(factuality_conf, int(entity_audit["preservation_rate"]))

    semantic_sim = int(validation.get("semantic_similarity_score", 95))

    response_payload = {
        "humanized_text": result["humanized_text"],
        "changes_summary": result.get("changes_summary", ""),
        "extracted_entities": result["extracted_entities"],
        "meaning_validation": meaning,
        "factuality_validation": factuality,
        "warnings": list(dict.fromkeys(all_warnings)),
        # Verification Pipeline exposed fields
        "meaning_preserved": meaning_preserved,
        "entities_preserved": entity_audit["entities_preserved"],
        "unsupported_claims_detected": unsupported_claims_detected,
        "factuality_confidence": factuality_conf,
        "preserved_terms": entity_audit["entities_preserved"],
        "semantic_similarity_score": semantic_sim,
        "robotic_analysis": robotic_report,
        "entity_guardrail": entity_audit
    }

    if not req.api_key:
        _put_in_cache(cache_key, response_payload)

    try:
        auth_user = get_user_by_token(_extract_bearer_token(authorization))
        if auth_user:
            record_user_activity(
                auth_user["id"],
                req.context,
                req.tone,
                req.minimal_rewrite,
                text,
                result["humanized_text"],
            )
    except Exception:
        pass

    return response_payload

@app.post("/humanize-stream")
@app.post("/api/humanize-stream")
async def process_stream(req: HumanizeRequest, authorization: str | None = Header(default=None)):
    text = req.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Enter some text before humanizing.")
    if len(text) > MAX_TEXT_CHARS:
        raise HTTPException(status_code=413, detail="Text is limited to 20,000 characters.")

    cache_key = (text, req.context, req.tone, req.minimal_rewrite, req.provider, req.model)

    async def event_generator():
        # Instant cache return for repeated queries
        if not req.api_key:
            cached = _get_from_cache(cache_key)
            if cached:
                yield cached["humanized_text"]
                yield f"\n\n___METADATA___:{json.dumps(cached)}"
                return

        accumulated_chunks = []
        # Phase 1 (Instant): Stream text chunks directly as generated
        try:
            async for chunk in humanize_stream(
                text,
                req.context,
                req.tone,
                req.minimal_rewrite,
                api_key=req.api_key,
                provider=req.provider,
                model_override=req.model
            ):
                accumulated_chunks.append(chunk)
                yield chunk
        except Exception:
            from app.utils.heuristic_humanizer import heuristic_humanize
            fallback = heuristic_humanize(text, req.context, req.tone, req.minimal_rewrite)
            txt = fallback["humanized_text"]
            accumulated_chunks.append(txt)
            yield txt

        final_text = "".join(accumulated_chunks).strip()
        if not final_text:
            final_text = text

        # Phase 2 (Background/Tail-End): Concurrently trigger entity checks, robotic analysis, and verification
        async def run_entity_and_robotic():
            audit = detailed_entity_audit(text, final_text)
            robotic = analyze_robotic_language(text, final_text)
            raw_warn = list(compare_entities(text, final_text))
            extracted = extract_entities(text)
            return audit, robotic, raw_warn, extracted

        async def run_verification():
            return validate(
                text,
                final_text,
                api_key=req.api_key,
                provider=req.provider,
                model_override=req.model,
                deep_validation=False
            )

        (audit, robotic, raw_warn, extracted), validation = await asyncio.gather(
            run_entity_and_robotic(),
            run_verification()
        )

        meaning = {k: validation[k] for k in ("meaning_status", "meaning_explanation", "changed_facts", "added_claims", "omitted_claims", "review_warnings")}
        factuality = {k: validation[k] for k in ("factuality_status", "factuality_explanation", "changed_facts", "added_claims", "omitted_claims", "review_warnings")}
        
        all_warnings = list(raw_warn) + list(validation.get("review_warnings", []))
        if all_warnings:
            if meaning["meaning_status"] == "Passed":
                meaning["meaning_status"] = "Review recommended"
            if factuality["factuality_status"] == "Passed":
                factuality["factuality_status"] = "Review recommended"
        all_warnings.append("Automated checks can miss errors and do not verify claims against external sources. Review important content.")

        meaning_preserved = bool(validation.get("meaning_preserved", True) and audit["is_100_percent_preserved"])
        unsupported_claims_detected = bool(validation.get("unsupported_claims_detected", False) or bool(validation.get("added_claims", [])))
        factuality_conf = int(validation.get("factuality_confidence", 98))
        if not audit["is_100_percent_preserved"]:
            factuality_conf = min(factuality_conf, int(audit["preservation_rate"]))

        metadata_payload = {
            "humanized_text": final_text,
            "changes_summary": "Naturally refined for human cadence and flow while preserving entities and meaning.",
            "extracted_entities": extracted,
            "meaning_validation": meaning,
            "factuality_validation": factuality,
            "warnings": list(dict.fromkeys(all_warnings)),
            "meaning_preserved": meaning_preserved,
            "entities_preserved": audit["entities_preserved"],
            "unsupported_claims_detected": unsupported_claims_detected,
            "factuality_confidence": factuality_conf,
            "preserved_terms": audit["entities_preserved"],
            "semantic_similarity_score": int(validation.get("semantic_similarity_score", 95)),
            "robotic_analysis": robotic,
            "entity_guardrail": audit
        }

        if not req.api_key:
            _put_in_cache(cache_key, metadata_payload)

        try:
            auth_user = get_user_by_token(_extract_bearer_token(authorization))
            if auth_user:
                record_user_activity(
                    auth_user["id"],
                    req.context,
                    req.tone,
                    req.minimal_rewrite,
                    text,
                    final_text,
                )
        except Exception:
            pass

        # Phase 3 (Completion): Special chunk containing Pass 2 metadata
        yield f"\n\n___METADATA___:{json.dumps(metadata_payload)}"

    return StreamingResponse(
        event_generator(),
        media_type="text/plain; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )

@app.post("/api/humanize-document")
async def humanize_document(file: UploadFile = File(...), context: str = "General Professional Writing", tone: str = "Natural", minimal_rewrite: bool = False):
    from app.schemas import HumanizeRequest
    data = await file.read(5 * 1024 * 1024 + 1)
    try:
        extracted = extract_document(file.filename or "upload", data)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    try:
        opts = HumanizeRequest(text=extracted["extracted_text"], context=context, tone=tone, minimal_rewrite=minimal_rewrite)
    except Exception as e:
        raise HTTPException(status_code=422, detail="Unsupported writing context or tone.") from e
    return {"extraction": extracted, "result": process(opts)}

@app.post("/api/humanize-media")
async def humanize_media(
    file: UploadFile = File(...),
    context: str = "General Professional Writing",
    tone: str = "Natural",
    minimal_rewrite: bool = False
):
    from app.schemas import HumanizeRequest
    data = await file.read(MAX_MEDIA_BYTES + 1)
    if len(data) > MAX_MEDIA_BYTES:
        raise HTTPException(status_code=413, detail="The media file exceeds the 25 MB upload limit.")
    try:
        extracted = extract_media_file(file.filename or "media", data)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    try:
        opts = HumanizeRequest(text=extracted["extracted_text"], context=context, tone=tone, minimal_rewrite=minimal_rewrite)
    except Exception as e:
        raise HTTPException(status_code=422, detail="Unsupported writing context or tone.") from e
    return {"extraction": extracted, "result": process(opts)}

@app.post("/api/humanize-youtube")
def humanize_yt(
    req: YouTubeExtractRequest,
    context: str = "General Professional Writing",
    tone: str = "Natural",
    minimal_rewrite: bool = False
):
    from app.schemas import HumanizeRequest
    try:
        extracted = extract_youtube(req.url)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    try:
        opts = HumanizeRequest(text=extracted["extracted_text"], context=context, tone=tone, minimal_rewrite=minimal_rewrite)
    except Exception as e:
        raise HTTPException(status_code=422, detail="Unsupported writing context or tone.") from e
    return {"extraction": extracted, "result": process(opts)}

