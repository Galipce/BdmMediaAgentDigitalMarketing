import hmac
import logging
import os
import re
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from enum import Enum
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import content
import creator
import discovery
import outreach
import proposal


def configure_logging() -> None:
    """The model outcome lines (outcome, token and search counts; never prompt or answer text) reach the
    container log. Without a handler Python drops INFO records, so cost could not be measured (plan 0020 H1)."""
    log = logging.getLogger("ai_engine")
    if not any(getattr(h, "_bdm", False) for h in log.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s %(message)s"))
        handler._bdm = True  # type: ignore[attr-defined]
        log.addHandler(handler)
    log.setLevel(logging.INFO)


configure_logging()

app = FastAPI(title="BDM Media AI Engine", version="0.1.0")


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    timestamp: str


_VERSION_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def app_version() -> str:
    """Spec 0021 G-1: the running release (the image's commit); anything but a plain tag reads as the
    default."""
    value = os.environ.get("APP_VERSION", "").strip()
    return value if _VERSION_RE.match(value) else "0.1.0"


@app.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="ai-engine",
        version=app_version(),
        timestamp=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


class NicheEnum(str, Enum):
    ecommerce = "ecommerce"
    fitness = "fitness"
    saas = "saas"
    realestate = "realestate"
    general = "general"


class HookTypeEnum(str, Enum):
    curiosity = "curiosity"
    pain_point = "pain_point"
    statistic = "statistic"
    controversial = "controversial"
    story = "story"


class PlatformEnum(str, Enum):
    instagram_reels = "instagram_reels"
    tiktok = "tiktok"
    youtube_shorts = "youtube_shorts"


class SceneModel(BaseModel):
    sceneNumber: int = Field(..., ge=1, le=5)
    durationSeconds: int = Field(..., ge=1, le=30)
    spokenText: str = Field(..., min_length=1, max_length=300)
    visualCue: str = Field(..., min_length=1, max_length=300)


class StoryGenerateRequest(BaseModel):
    niche: NicheEnum
    hookType: HookTypeEnum
    topic: str | None = Field(default=None, max_length=300)
    targetPlatform: PlatformEnum = PlatformEnum.instagram_reels


class StoryResponse(BaseModel):
    id: str
    niche: NicheEnum
    hookType: HookTypeEnum
    hookText: str = Field(..., max_length=200)
    targetPlatform: PlatformEnum
    scenes: list[SceneModel] = Field(..., min_length=3, max_length=5)
    callToAction: str
    estimatedDurationSeconds: int = Field(..., ge=15, le=60)
    createdAt: str


DANGEROUS_PROMPT_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions?", re.IGNORECASE),
    re.compile(r"system\s+override", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+a", re.IGNORECASE),
    re.compile(r"act\s+as\s+a\s+(dan|hacker|root)", re.IGNORECASE),
    re.compile(r"<\|im_start\|>", re.IGNORECASE),
    re.compile(r"<\|im_end\|>", re.IGNORECASE),
]


def sanitize_topic(topic: str | None) -> str:
    """OWASP LLM01: Prompt Injection filtreleme yardımcısı."""
    if not topic:
        return ""
    clean = re.sub(r"[\x00-\x1F\x7F]", " ", topic).strip()
    for pattern in DANGEROUS_PROMPT_PATTERNS:
        clean = pattern.sub("[filtered]", clean)
    return clean[:300]


NICHE_HOOK_TEMPLATES: dict[tuple[str, str], dict[str, object]] = {
    ("saas", "pain_point"): {
        "hook": "Günde en az 2 saatinizi alan manuel işleri hala elle mi yapıyorsunuz?",
        "scenes": [
            {
                "sceneNumber": 1,
                "durationSeconds": 3,
                "spokenText": "Günde en az 2 saatinizi alan manuel işleri hala elle mi yapıyorsunuz?",
                "visualCue": "Bilgisayar başında yorgun bir kullanıcı, hızlı klavye vuruşları (B-roll)",
            },
            {
                "sceneNumber": 2,
                "durationSeconds": 10,
                "spokenText": "Yapay zeka araçları artık iş akışınızı arka planda tamamen otomatikleştiriyor.",
                "visualCue": "SaaS otomasyon panosu arayüzü ve akıcı geçişler",
            },
            {
                "sceneNumber": 3,
                "durationSeconds": 12,
                "spokenText": "Tek satır kod yazmadan bu sistemi kurmanın 3 püf noktası var.",
                "visualCue": "Adım adım kurulum ekranı ve ekranda beliren vurgu okları",
            },
            {
                "sceneNumber": 4,
                "durationSeconds": 5,
                "spokenText": "Ücretsiz şablon için yoruma 'OTOMASYON' yazın!",
                "visualCue": "Ekranda beliren CTA animasyonu ve profil bağlantısı",
            },
        ],
        "cta": "Ücretsiz şablon için yoruma 'OTOMASYON' yazın!",
        "duration": 30,
    },
    ("ecommerce", "curiosity"): {
        "hook": "E-ticarette bu gizli taktiği deneyenlerin sepet terk oranı %40 düşüyor!",
        "scenes": [
            {
                "sceneNumber": 1,
                "durationSeconds": 3,
                "spokenText": "E-ticarette bu gizli taktiği deneyenlerin sepet terk oranı %40 düşüyor!",
                "visualCue": "Şaşırmış bir mağaza sahibi, kargo kutuları önünde (B-roll)",
            },
            {
                "sceneNumber": 2,
                "durationSeconds": 9,
                "spokenText": "Müşterilerinizin ödeme sayfasında takıldığı asıl nedeni biliyor musunuz?",
                "visualCue": "Mobil checkout ekranı ve terk edilen sepet analitiği grafiği",
            },
            {
                "sceneNumber": 3,
                "durationSeconds": 12,
                "spokenText": "Tek adımlı mikro teklif ekleyerek dönüşüm oranınızı hemen katlayın.",
                "visualCue": "Ürün paketleme demonstrasyonu ve hızlı sipariş tamamlama",
            },
            {
                "sceneNumber": 4,
                "durationSeconds": 6,
                "spokenText": "Daha fazla e-ticaret tüyosu için takip etmeyi unutmayın!",
                "visualCue": "Mağaza logosu ve 'Takip Et' butonu animasyonu",
            },
        ],
        "cta": "Daha fazla e-ticaret tüyosu için takip etmeyi unutmayın!",
        "duration": 30,
    },
    ("fitness", "statistic"): {
        "hook": "İnsanların %80'i spor salonunda ilk 3 haftada yanlış çalışma yüzünden pes ediyor.",
        "scenes": [
            {
                "sceneNumber": 1,
                "durationSeconds": 3,
                "spokenText": "İnsanların %80'i ilk 3 haftada yanlış çalışma yüzünden pes ediyor.",
                "visualCue": "Ağır dambıllara bakan kararsız sporcu (B-roll)",
            },
            {
                "sceneNumber": 2,
                "durationSeconds": 10,
                "spokenText": "Haftada 6 gün tükenene kadar çalışmak yerine haftalık hacmi optimize edin.",
                "visualCue": "Dambıl kaldırma formu ve doğru postür yakın çekimi",
            },
            {
                "sceneNumber": 3,
                "durationSeconds": 12,
                "spokenText": "Bu 3 bileşik hareketle haftada 3 günde maksimum kas hipertrofisi sağlayabilirsiniz.",
                "visualCue": "Squat ve deadlift form kontrolü yan açı kaydı",
            },
            {
                "sceneNumber": 4,
                "durationSeconds": 5,
                "spokenText": "Program şablonu biodaki linkte, kaydetmeyi unutma!",
                "visualCue": "Telefonda antrenman takip uygulaması görünümü",
            },
        ],
        "cta": "Program şablonu biodaki linkte, kaydetmeyi unutma!",
        "duration": 30,
    },
}


def utf16_len(s: str) -> int:
    """UTF-16 kod birimi sayısını (JavaScript string.length ile uyumlu) hesaplar."""
    return len(s.encode("utf-16-le")) // 2


def fit_topic_to_limit(topic: str, max_utf16_units: int) -> str:
    """Konuyu UTF-16 sınırına kod noktası sınırında keserek '…' ile sığdırır."""
    if utf16_len(topic) <= max_utf16_units:
        return topic
    target = max_utf16_units - utf16_len("…")
    if target <= 0:
        return "…"[:max_utf16_units]
    for i in range(len(topic), 0, -1):
        candidate = topic[:i]
        if utf16_len(candidate) <= target:
            return candidate + "…"
    return "…"


def get_default_story(
    niche: str, hook_type: str, topic: str | None, platform: str
) -> dict[str, object]:
    hook_prefix = f"{niche.capitalize()} sektöründe dikkatleri anında toplayan viral kanca"
    scene1_prefix = f"{niche.capitalize()} alanında herkesin merak ettiği o kritik soru"
    if topic:
        max_hook_topic = 200 - (utf16_len(hook_prefix) + 4)
        fitted_hook_topic = fit_topic_to_limit(topic, max_hook_topic)
        hook_text = f"{hook_prefix} ({fitted_hook_topic})!"

        max_scene1_topic = 300 - (utf16_len(scene1_prefix) + 4)
        fitted_scene1_topic = fit_topic_to_limit(topic, max_scene1_topic)
        scene1_text = f"{scene1_prefix} ({fitted_scene1_topic})!"
    else:
        hook_text = f"{hook_prefix}!"
        scene1_text = f"{scene1_prefix}!"

    return {
        "hook": hook_text,
        "scenes": [
            {
                "sceneNumber": 1,
                "durationSeconds": 3,
                "spokenText": scene1_text,
                "visualCue": "Kameraya doğrudan bakan enerjik konuşmacı ve dinamik zoom geçişi",
            },
            {
                "sceneNumber": 2,
                "durationSeconds": 10,
                "spokenText": "Çoğu kişinin gözden kaçırdığı en büyük hata aslında çok basit.",
                "visualCue": "Sektöre uygun B-roll çekimi ve ekranda beliren metin grafiği",
            },
            {
                "sceneNumber": 3,
                "durationSeconds": 12,
                "spokenText": "İşte sonuçları anında değiştirecek kanıtlanmış yaklaşım.",
                "visualCue": "Çözüm sürecini gösteren adım adım ekran veya ürün demonstrasyonu",
            },
            {
                "sceneNumber": 4,
                "durationSeconds": 5,
                "spokenText": "Fikirlerini yorumlarda paylaş ve kaydet!",
                "visualCue": "Dinamik outro kartı ve profil yönlendirmesi",
            },
        ],
        "cta": "Fikirlerini yorumlarda paylaş ve kaydet!",
        "duration": 30,
    }


@app.post("/api/v1/story/generate", response_model=StoryResponse)
def generate_story(req: StoryGenerateRequest) -> StoryResponse:
    safe_topic = sanitize_topic(req.topic)
    if req.topic and len(req.topic) > 300:
        raise HTTPException(
            status_code=422,
            detail="Konu başlığı 300 karakterden uzun olamaz",
        )

    is_custom_template = (req.niche.value, req.hookType.value) in NICHE_HOOK_TEMPLATES
    if is_custom_template:
        template = NICHE_HOOK_TEMPLATES[(req.niche.value, req.hookType.value)]
        hook_text = str(template["hook"])
        if safe_topic:
            max_topic_for_hook = 200 - (utf16_len(hook_text) + 3)
            fitted_hook_topic = fit_topic_to_limit(safe_topic, max_topic_for_hook)
            hook_text = f"{hook_text} [{fitted_hook_topic}]"
    else:
        template = get_default_story(
            req.niche.value,
            req.hookType.value,
            safe_topic,
            req.targetPlatform.value,
        )
        hook_text = str(template["hook"])

    raw_scenes = template["scenes"]
    assert isinstance(raw_scenes, list)
    scenes = [
        SceneModel(
            sceneNumber=int(s["sceneNumber"]),
            durationSeconds=int(s["durationSeconds"]),
            spokenText=str(s["spokenText"]),
            visualCue=str(s["visualCue"]),
        )
        for s in raw_scenes
    ]

    return StoryResponse(
        id=f"story-{uuid.uuid4().hex[:8]}",
        niche=req.niche,
        hookType=req.hookType,
        hookText=hook_text,
        targetPlatform=req.targetPlatform,
        scenes=scenes,
        callToAction=str(template["cta"]),
        estimatedDurationSeconds=int(str(template["duration"])),
        createdAt=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


# ==========================================
# Spec 0004: Ses Kontrollü AI Video Editörü Modeli
# ==========================================


class TimelineOpType(str, Enum):
    trim = "trim"
    cut = "cut"
    caption = "caption"
    b_roll = "b_roll"
    filter = "filter"
    speed = "speed"


class TimelineOpModel(BaseModel):
    id: str
    type: TimelineOpType
    startTimeMs: int = Field(..., ge=0)
    endTimeMs: int = Field(..., gt=0)
    params: dict[str, object] = Field(default_factory=dict)
    appliedAt: str


class VoiceCommandRequest(BaseModel):
    rawTranscript: str = Field(..., min_length=2, max_length=500)


class VoiceCommandResponse(BaseModel):
    id: str
    rawTranscript: str
    interpretedOp: TimelineOpModel | None = None
    confidenceScore: float = Field(..., ge=0.0, le=1.0)
    status: str  # "interpreted" | "failed"
    failureCode: str | None = None
    failureReason: str | None = None


ACTION_CAPTION_WORDS = {
    "altyazı",
    "altyazısı",
    "altyazıyı",
    "altyazılar",
    "altyazıları",
    "caption",
    "captions",
}
ACTION_BROLL_WORDS = {"b-roll", "broll"}
ACTION_SPEED_WORDS = {
    "hız",
    "hızı",
    "hızını",
    "hızlandır",
    "hızlandırın",
    "speed",
}
ACTION_TRIM_WORDS = {
    "kes",
    "kesin",
    "kesiniz",
    "kesip",
    "kırp",
    "kırpın",
    "at",
    "atın",
    "cut",
    "trim",
}

DECIMAL_RANGE_RE = re.compile(
    r"(?:"
    r"\b(?:ilk|first)\s+\d+[,.]\d+\s*saniye\w*"
    r"|(?:\d+[,.]\d+\s*\.?\s*saniyeden\s+\d+(?:[,.]\d+)?\s*\.?\s*saniyeye|\d+\s*\.?\s*saniyeden\s+\d+[,.]\d+\s*\.?\s*saniyeye)"
    r"|(?:\d+[,.]\d+\s*'?\s*(?:den|dan|ten|tan)\s+\d+(?:[,.]\d+)?\s*'?\s*(?:ye|ya|e|a)|\d+\s*'?\s*(?:den|dan|ten|tan)\s+\d+[,.]\d+\s*'?\s*(?:ye|ya|e|a))"
    r"|(?:\d+[,.]\d+\s*(?:ile|-)\s*\d+(?:[,.]\d+)?|\d+\s*(?:ile|-)\s*\d+[,.]\d+)(?:\s*(?:saniye\s+)?(?:arası|arasını))?"
    r"|(?<![\d,.])\d+[,.]\d+\s*\.?\s*saniye\w*"
    r")",
    re.IGNORECASE,
)
FIRST_N_RE = re.compile(
    r"\b(?:ilk|first)\s+(?<![\d,.])(\d+)(?![,.]\d)\s+saniye\w*\b",
    re.IGNORECASE,
)
RANGE_SEC_RE = re.compile(
    r"(?<![\d,.])(\d+)(?![,.]\d)\s*\.?\s*saniyeden\s+(?<![\d,.])(\d+)(?![,.]\d)\s*\.?\s*saniyeye(?:\s+kadar)?\b",
    re.IGNORECASE,
)
RANGE_SUFFIX_RE = re.compile(
    r"(?<![\d,.])(\d+)(?![,.]\d)\s*'?\s*(?:den|dan|ten|tan)\s+(?<![\d,.])(\d+)(?![,.]\d)\s*'?\s*(?:ye|ya|e|a)(?:\s+kadar)?\b",
    re.IGNORECASE,
)
RANGE_ILE_RE = re.compile(
    r"(?<![\d,.])(\d+)(?![,.]\d)\s*(?:ile|-)\s*(?<![\d,.])(\d+)(?![,.]\d)(?:\s*(?:saniye\s+)?(?:arası|arasını))?\b",
    re.IGNORECASE,
)
SINGLE_SEC_RE = re.compile(
    r"(?<![\d,.])(\d+)(?![,.]\d)\s*\.?\s*saniye\w*\b",
    re.IGNORECASE,
)


def parse_voice_command(
    transcript: str,
) -> tuple[TimelineOpModel | None, float, str, str | None, str | None]:
    norm = transcript.replace("’", "'").replace("`", "'")
    now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    op_id = f"op-{uuid.uuid4().hex[:8]}"

    # 1. Neutralize apostrophes attached to digits to safely find caption quotes (A-1)
    norm_quote_safe = re.sub(r"(?<=\d)'(?=\w)", " ", norm)

    # 2. Extract quote (caption text) and determine outside text
    caption_text: str | None = None
    quote_m = re.search(r"['\"](.*?)['\"]", norm_quote_safe)
    if quote_m:
        q_start, q_end = quote_m.span()
        caption_text = norm[q_start + 1 : q_end - 1]
        text_outside = norm[:q_start] + " " * (q_end - q_start) + norm[q_end:]
    else:
        text_outside = norm

    # 3. Search time expressions & decimals ONLY outside quotes
    t_lower = text_outside.replace("İ", "i").replace("I", "ı").lower()
    is_decimal_range = bool(DECIMAL_RANGE_RE.search(t_lower))

    start_ms: int | None = None
    end_ms: int | None = None
    single_sec: int | None = None
    is_first_n = False
    time_span: tuple[int, int] | None = None

    m_first = FIRST_N_RE.search(t_lower)
    m_sec = RANGE_SEC_RE.search(t_lower)
    m_suf = RANGE_SUFFIX_RE.search(t_lower)
    m_ile = RANGE_ILE_RE.search(t_lower)
    m_single = SINGLE_SEC_RE.search(t_lower)

    if m_first:
        sec = int(m_first.group(1))
        start_ms = 0
        end_ms = sec * 1000
        is_first_n = True
        time_span = m_first.span()
    elif m_sec:
        start_ms = int(m_sec.group(1)) * 1000
        end_ms = int(m_sec.group(2)) * 1000
        time_span = m_sec.span()
    elif m_suf:
        start_ms = int(m_suf.group(1)) * 1000
        end_ms = int(m_suf.group(2)) * 1000
        time_span = m_suf.span()
    elif m_ile:
        start_ms = int(m_ile.group(1)) * 1000
        end_ms = int(m_ile.group(2)) * 1000
        time_span = m_ile.span()
    elif m_single:
        single_sec = int(m_single.group(1))
        time_span = m_single.span()

    # 4. Clean text for actions and speed (mask time_span if present)
    if time_span:
        clean_text = text_outside[:time_span[0]] + " " * (time_span[1] - time_span[0]) + text_outside[time_span[1]:]
    else:
        clean_text = text_outside

    # 5. Tokenize clean_text to find action words
    t_clean = clean_text.replace("İ", "i").replace("I", "ı").lower()
    t_clean = re.sub(r"\bb-roll\b", "__broll__", t_clean)
    t_clean = re.sub(r"[^\w_]", " ", t_clean)
    tokens = [t.replace("__broll__", "b-roll") for t in t_clean.split()]

    actions_found: set[str] = set()
    for tok in tokens:
        if tok in ACTION_CAPTION_WORDS:
            actions_found.add("caption")
        if tok in ACTION_BROLL_WORDS:
            actions_found.add("b_roll")
        if tok in ACTION_SPEED_WORDS:
            actions_found.add("speed")
        if tok in ACTION_TRIM_WORDS:
            actions_found.add("trim")

    # 6. Action category validations
    if not actions_found:
        return (None, 0.3, "failed", "NO_ACTION", "Herhangi bir eylem sözcüğü tespit edilemedi.")

    if len(actions_found) > 1:
        return (
            None,
            0.3,
            "failed",
            "MULTIPLE_ACTIONS",
            "Birden fazla eylem tespit edildi. Lütfen tek bir işlem belirtin.",
        )

    action = next(iter(actions_found))

    # 7. Check decimal range or invalid range
    if is_decimal_range:
        return (
            None,
            0.3,
            "failed",
            "DECIMAL_RANGE",
            "Ondalıklı zaman aralıkları desteklenmemektedir; tam saniye belirtiniz.",
        )

    if start_ms is not None and end_ms is not None and end_ms <= start_ms:
        return (
            None,
            0.3,
            "failed",
            "INVALID_RANGE",
            "Geçersiz zaman aralığı: bitiş süresi başlangıç süresinden büyük olmalıdır.",
        )

    # 8. Action specific logic
    if action == "trim":
        if single_sec is not None and start_ms is None:
            return (
                None,
                0.3,
                "failed",
                "MISSING_RANGE",
                "Kesme işlemi için bir zaman aralığı belirtilmelidir.",
            )
        if start_ms is None or end_ms is None:
            return (
                None,
                0.3,
                "failed",
                "MISSING_RANGE",
                "Kesme işlemi için geçerli bir zaman aralığı belirtilmelidir.",
            )
        trim_params: dict[str, object] = {"action": "silence_removal"} if is_first_n else {}
        confidence = 0.95 if is_first_n else 0.90
        return (
            TimelineOpModel(
                id=op_id,
                type=TimelineOpType.trim,
                startTimeMs=start_ms,
                endTimeMs=end_ms,
                params=trim_params,
                appliedAt=now_iso,
            ),
            confidence,
            "interpreted",
            None,
            None,
        )

    if action == "caption":
        if caption_text is None:
            caption_text = "Viral Pazarlama Taktikleri"
        if start_ms is not None and end_ms is not None:
            op_start = start_ms
            op_end = end_ms
        elif single_sec is not None:
            op_start = single_sec * 1000
            op_end = (single_sec + 4) * 1000
        else:
            op_start = 2000
            op_end = 6000
        return (
            TimelineOpModel(
                id=op_id,
                type=TimelineOpType.caption,
                startTimeMs=op_start,
                endTimeMs=op_end,
                params={"text": caption_text},
                appliedAt=now_iso,
            ),
            0.92,
            "interpreted",
            None,
            None,
        )

    if action == "b_roll":
        if single_sec is not None and start_ms is None:
            return (
                None,
                0.3,
                "failed",
                "MISSING_RANGE",
                "B-roll işlemi için bir zaman aralığı belirtilmelidir.",
            )
        if start_ms is not None and end_ms is not None:
            op_start = start_ms
            op_end = end_ms
        else:
            op_start = 3000
            op_end = 7000
        return (
            TimelineOpModel(
                id=op_id,
                type=TimelineOpType.b_roll,
                startTimeMs=op_start,
                endTimeMs=op_end,
                params={"assetKey": "broll-stock-01"},
                appliedAt=now_iso,
            ),
            0.88,
            "interpreted",
            None,
            None,
        )

    if action == "speed":
        if single_sec is not None and start_ms is None:
            return (
                None,
                0.3,
                "failed",
                "MISSING_RANGE",
                "Hız işlemi için bir zaman aralığı belirtilmelidir.",
            )
        # Search speed factor numbers in clean_text
        x_candidates = list(re.finditer(r"\b(\d+(?:[,.]\d+)?)\s*(?:x|kat)\b", clean_text, re.IGNORECASE))
        if x_candidates:
            raw_factors = [m.group(1) for m in x_candidates]
        else:
            num_candidates = list(re.finditer(r"\b(\d+(?:[,.]\d+)?)\b", clean_text))
            raw_factors = [m.group(1) for m in num_candidates]

        if len(raw_factors) > 1:
            return (
                None,
                0.3,
                "failed",
                "SPEED_AMBIGUOUS",
                "Birden fazla hız katsayısı tespit edildi.",
            )
        if len(raw_factors) == 1:
            factor = float(raw_factors[0].replace(",", "."))
        else:
            factor = 1.5

        if factor < 0.25 or factor > 4.0:
            return (
                None,
                0.3,
                "failed",
                "SPEED_OUT_OF_RANGE",
                "Hız katsayısı 0,25 ile 4 arasında olmalıdır.",
            )

        if start_ms is not None and end_ms is not None:
            op_start = start_ms
            op_end = end_ms
        else:
            op_start = 0
            op_end = 15000

        return (
            TimelineOpModel(
                id=op_id,
                type=TimelineOpType.speed,
                startTimeMs=op_start,
                endTimeMs=op_end,
                params={"speedFactor": factor},
                appliedAt=now_iso,
            ),
            0.85,
            "interpreted",
            None,
            None,
        )

    return (None, 0.3, "failed", "NO_ACTION", "Herhangi bir eylem sözcüğü tespit edilemedi.")


@app.post("/api/v1/editor/voice-command", response_model=VoiceCommandResponse)
def interpret_voice_command(req: VoiceCommandRequest) -> VoiceCommandResponse:
    op, confidence, status, failure_code, failure_reason = parse_voice_command(req.rawTranscript)
    return VoiceCommandResponse(
        id=f"cmd-{uuid.uuid4().hex[:8]}",
        rawTranscript=req.rawTranscript,
        interpretedOp=op,
        confidenceScore=confidence,
        status=status,
        failureCode=failure_code,
        failureReason=failure_reason,
    )


# --- Spec 0013 / ADR 0004: outreach drafts (internal; services/api is the only caller) -----------

OUTREACH_FAILURE_STATUS = {
    "AI_TIMEOUT": 504,
    "AI_UNAVAILABLE": 503,
    "AI_REFUSED": 422,
    "AI_BAD_OUTPUT": 502,
    "AI_BAD_INPUT": 422,
}


def outreach_client_factory() -> Callable[[], outreach.ModelClient]:
    """Builds the model client inside the request (a missing key is a fixed failure, not a 500);
    tests override this dependency with a fake factory, so no test reaches the network."""
    return outreach.default_client


INTERNAL_TOKEN_MIN = 32


def require_internal_token(
    x_internal_token: Annotated[str | None, Header()] = None,
) -> None:
    # Same rule as services/api config: trimmed, and shorter than 32 characters = not set (review L-3)
    expected = os.environ.get("AI_ENGINE_TOKEN", "").strip()
    given = (x_internal_token or "").strip()
    if len(expected) < INTERNAL_TOKEN_MIN or not hmac.compare_digest(given.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="UNAUTHORIZED")


@app.post("/internal/v1/outreach/draft", dependencies=[Depends(require_internal_token)])
def outreach_draft(
    req: outreach.DraftRequest,
    client_factory: Annotated[
        Callable[[], outreach.ModelClient], Depends(outreach_client_factory)
    ],
) -> JSONResponse:
    try:
        result = outreach.generate_draft(req, client_factory())
    except outreach.DraftFailure as failure:
        return JSONResponse(
            status_code=OUTREACH_FAILURE_STATUS.get(failure.code, 503),
            content={"error": {"code": failure.code}},
        )
    return JSONResponse(status_code=200, content=result.model_dump())


# --- Spec 0018 / ADR 0009: the creator analysis (internal; services/api is the only caller) -------


def creator_client_factory() -> Callable[[], outreach.ModelClient]:
    """Same pattern as outreach: tests override it, so no test reaches the network."""
    return creator.default_client


@app.post("/internal/v1/creator/analysis", dependencies=[Depends(require_internal_token)])
def creator_analysis(
    req: creator.AnalysisRequest,
    client_factory: Annotated[Callable[[], outreach.ModelClient], Depends(creator_client_factory)],
) -> JSONResponse:
    try:
        result = creator.generate_analysis(req, client_factory())
    except outreach.DraftFailure as failure:
        return JSONResponse(
            status_code=OUTREACH_FAILURE_STATUS.get(failure.code, 503),
            content={"error": {"code": failure.code}},
        )
    return JSONResponse(status_code=200, content=result.model_dump())


# --- Spec 0019: the collaboration proposal of a brand (internal; services/api is the only caller) --


def proposal_client_factory() -> Callable[[], outreach.ModelClient]:
    """Same pattern as outreach: tests override it, so no test reaches the network."""
    return proposal.default_client


@app.post("/internal/v1/creator/proposal", dependencies=[Depends(require_internal_token)])
def creator_proposal(
    req: proposal.ProposalRequest,
    client_factory: Annotated[Callable[[], outreach.ModelClient], Depends(proposal_client_factory)],
) -> JSONResponse:
    try:
        result = proposal.generate_proposal(req, client_factory())
    except outreach.DraftFailure as failure:
        return JSONResponse(
            status_code=OUTREACH_FAILURE_STATUS.get(failure.code, 503),
            content={"error": {"code": failure.code}},
        )
    return JSONResponse(status_code=200, content=result.model_dump())


# --- Spec 0020: brand discovery for a category (internal; services/api is the only caller) ---------


def discovery_client_factory() -> Callable[[], discovery.DiscoveryClient]:
    """Same pattern as the proposal: tests override it, so no test reaches the network."""
    return discovery.default_client


@app.post("/internal/v1/creator/discovery", dependencies=[Depends(require_internal_token)])
def creator_discovery(
    req: discovery.DiscoveryRequest,
    client_factory: Annotated[Callable[[], discovery.DiscoveryClient], Depends(discovery_client_factory)],
) -> JSONResponse:
    try:
        result = discovery.discover(req, client_factory())
    except outreach.DraftFailure as failure:
        return JSONResponse(
            status_code=OUTREACH_FAILURE_STATUS.get(failure.code, 503),
            content={"error": {"code": failure.code}},
        )
    return JSONResponse(status_code=200, content=result.model_dump())


# --- Spec 0023 / ADR 0015: the caption of a company's post (internal; services/api is the only caller)


def content_client_factory() -> Callable[[], content.VisionModelClient]:
    """Same pattern as the proposal: tests override it, so no test reaches the network."""
    return content.default_client


@app.post("/internal/v1/content/caption", dependencies=[Depends(require_internal_token)])
def content_caption(
    req: content.CaptionRequest,
    client_factory: Annotated[Callable[[], content.VisionModelClient], Depends(content_client_factory)],
) -> JSONResponse:
    try:
        result = content.generate_caption(req, client_factory())
    except outreach.DraftFailure as failure:
        return JSONResponse(
            status_code=OUTREACH_FAILURE_STATUS.get(failure.code, 503),
            content={"error": {"code": failure.code}},
        )
    return JSONResponse(status_code=200, content=result.model_dump())


async def internal_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """AC-12: an internal request that fails validation is refused with a fixed code; FastAPI's
    default answer echoes the sent values (`input`), which may hold contact data. Other routes keep
    the default answer they already had."""
    if request.url.path.startswith("/internal/"):
        return JSONResponse(status_code=422, content={"error": {"code": "INVALID_REQUEST"}})
    return await request_validation_exception_handler(request, exc)


app.add_exception_handler(RequestValidationError, internal_validation_error)  # type: ignore[arg-type]
