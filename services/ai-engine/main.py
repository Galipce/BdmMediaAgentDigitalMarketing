import re
import uuid
from datetime import UTC, datetime
from enum import Enum

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="BDM Media AI Engine", version="0.1.0")


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    timestamp: str


@app.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="ai-engine",
        version="0.1.0",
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
    hookText: str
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


def get_default_story(
    niche: str, hook_type: str, topic: str | None, platform: str
) -> dict[str, object]:
    topic_str = f" ({topic})" if topic else ""
    return {
        "hook": f"{niche.capitalize()} sektöründe dikkatleri anında toplayan viral kanca{topic_str}!",
        "scenes": [
            {
                "sceneNumber": 1,
                "durationSeconds": 3,
                "spokenText": f"{niche.capitalize()} alanında herkesin merak ettiği o kritik soru{topic_str}!",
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

    template = NICHE_HOOK_TEMPLATES.get(
        (req.niche.value, req.hookType.value),
        get_default_story(
            req.niche.value,
            req.hookType.value,
            safe_topic,
            req.targetPlatform.value,
        ),
    )

    hook_text = str(template["hook"])
    if safe_topic and safe_topic not in hook_text:
        hook_text = f"{hook_text} [{safe_topic}]"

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


def parse_voice_command(
    transcript: str,
) -> tuple[TimelineOpModel | None, float, str]:
    t = transcript.replace("İ", "i").replace("I", "ı").strip().lower()
    now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    op_id = f"op-{uuid.uuid4().hex[:8]}"

    # 1. Trim / Cut
    # "ilk 3 saniyedeki sessizliği at", "ilk 3 saniyeyi kes"
    trim_match = re.search(r"(?:ilk|first)\s+(\d+)\s+saniye", t)
    if trim_match:
        sec = int(trim_match.group(1))
        return (
            TimelineOpModel(
                id=op_id,
                type=TimelineOpType.trim,
                startTimeMs=0,
                endTimeMs=sec * 1000,
                params={"action": "silence_removal"},
                appliedAt=now_iso,
            ),
            0.95,
            "interpreted",
        )

    range_match = re.search(r"(\d+)\s*(?:ile|-|den)\s*(\d+)", t)
    if range_match and any(w in t for w in ["kes", "kırp", "cut", "trim"]):
        start_sec = int(range_match.group(1))
        end_sec = int(range_match.group(2))
        if end_sec > start_sec:
            return (
                TimelineOpModel(
                    id=op_id,
                    type=TimelineOpType.trim,
                    startTimeMs=start_sec * 1000,
                    endTimeMs=end_sec * 1000,
                    params={},
                    appliedAt=now_iso,
                ),
                0.90,
                "interpreted",
            )

    # 2. Caption
    if "altyazı" in t or "caption" in t:
        text_match = re.search(r"['\"](.*?)['\"]", transcript)
        caption_text = (
            text_match.group(1) if text_match else "Viral Pazarlama Taktikleri"
        )
        time_match = re.search(r"(\d+)\s*\.?\s*saniye", t)
        start_ms = int(time_match.group(1)) * 1000 if time_match else 2000
        return (
            TimelineOpModel(
                id=op_id,
                type=TimelineOpType.caption,
                startTimeMs=start_ms,
                endTimeMs=start_ms + 4000,
                params={"text": caption_text},
                appliedAt=now_iso,
            ),
            0.92,
            "interpreted",
        )

    # 3. B-Roll
    if "b-roll" in t or "broll" in t or "ekran görüntüsü" in t:
        return (
            TimelineOpModel(
                id=op_id,
                type=TimelineOpType.b_roll,
                startTimeMs=3000,
                endTimeMs=7000,
                params={"assetKey": "broll-stock-01"},
                appliedAt=now_iso,
            ),
            0.88,
            "interpreted",
        )

    # 4. Speed
    if "hız" in t or "speed" in t or "hızlandır" in t:
        speed_match = re.search(r"(\d+(?:\.\d+)?)\s*x?", t)
        factor = float(speed_match.group(1)) if speed_match else 1.5
        return (
            TimelineOpModel(
                id=op_id,
                type=TimelineOpType.speed,
                startTimeMs=0,
                endTimeMs=15000,
                params={"speedFactor": factor},
                appliedAt=now_iso,
            ),
            0.85,
            "interpreted",
        )

    return (None, 0.3, "failed")


@app.post("/api/v1/editor/voice-command", response_model=VoiceCommandResponse)
def interpret_voice_command(req: VoiceCommandRequest) -> VoiceCommandResponse:
    op, confidence, status = parse_voice_command(req.rawTranscript)
    return VoiceCommandResponse(
        id=f"cmd-{uuid.uuid4().hex[:8]}",
        rawTranscript=req.rawTranscript,
        interpretedOp=op,
        confidenceScore=confidence,
        status=status,
    )
