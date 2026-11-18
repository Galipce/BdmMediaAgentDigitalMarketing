import pytest
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


# ==============================================================================
# CB-1: Eylem sözcüğü seçimi, tam sözcük eşleşmesi, tırnak içi koruması
# ==============================================================================


def test_cb1_caption_first_3_seconds():
    """CB-1: 'ilk 3 saniyeye X altyazısı ekle' -> caption 0–3000 ms, text='X' (kırpma DEĞİL)."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "ilk 3 saniyeye 'Giriş Başlığı' altyazısı ekle"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "interpreted"
    assert data["interpretedOp"] is not None
    assert data["interpretedOp"]["type"] == "caption"
    assert data["interpretedOp"]["startTimeMs"] == 0
    assert data["interpretedOp"]["endTimeMs"] == 3000
    assert data["interpretedOp"]["params"]["text"] == "Giriş Başlığı"


def test_cb1_ranged_caption_and_broll():
    """CB-1: Aralıklı altyazı ve b-roll tam aralığı kapsar."""
    # Caption with range
    res_cap = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "3 ile 7 saniye arası 'Önemli Nokta' altyazısı koy"},
    )
    assert res_cap.status_code == 200
    d_cap = res_cap.json()
    assert d_cap["status"] == "interpreted"
    assert d_cap["interpretedOp"]["type"] == "caption"
    assert d_cap["interpretedOp"]["startTimeMs"] == 3000
    assert d_cap["interpretedOp"]["endTimeMs"] == 7000
    assert d_cap["interpretedOp"]["params"]["text"] == "Önemli Nokta"

    # B-roll with range
    res_broll = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "3'ten 7'ye kadar b-roll videosu yerleştir"},
    )
    assert res_broll.status_code == 200
    d_broll = res_broll.json()
    assert d_broll["status"] == "interpreted"
    assert d_broll["interpretedOp"]["type"] == "b_roll"
    assert d_broll["interpretedOp"]["startTimeMs"] == 3000
    assert d_broll["interpretedOp"]["endTimeMs"] == 7000


def test_cb1_single_second_caption():
    """CB-1: Altyazıda tek '5. saniyeye' -> 5000–9000 ms (+4 sn)."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "5. saniyeye 'Dikkat' altyazısı ekle"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "interpreted"
    assert data["interpretedOp"]["type"] == "caption"
    assert data["interpretedOp"]["startTimeMs"] == 5000
    assert data["interpretedOp"]["endTimeMs"] == 9000
    assert data["interpretedOp"]["params"]["text"] == "Dikkat"


def test_cb1_word_boundary_kesinlikle_is_not_cut():
    """CB-1: 'kesinlikle' içeren cümle kesme işlemi olarak tanınmaz (tam sözcük kuralı)."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "Bu videoyu kesinlikle herkes izlemeli"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "failed"
    assert data["interpretedOp"] is None
    assert data["failureCode"] == "NO_ACTION"


def test_cb1_inflected_words_recognized():
    """CB-1: Türkçe ekleriyle tam sözcükler ('kesin', 'altyazısı') tanınır."""
    res1 = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "ilk 5 saniyeyi kesin"},
    )
    assert res1.status_code == 200
    d1 = res1.json()
    assert d1["status"] == "interpreted"
    assert d1["interpretedOp"]["type"] == "trim"
    assert d1["interpretedOp"]["startTimeMs"] == 0
    assert d1["interpretedOp"]["endTimeMs"] == 5000

    res2 = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "2. saniyeye kampanya altyazısı ekle"},
    )
    assert res2.status_code == 200
    d2 = res2.json()
    assert d2["status"] == "interpreted"
    assert d2["interpretedOp"]["type"] == "caption"


def test_cb1_quoted_action_word_not_counted_as_action():
    """CB-1: Tırnak içindeki 'kes' eylem sayılmaz, altyazı tek eylemdir."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "ilk 3 saniyeye 'Hemen kes ve izle' altyazısı ekle"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "interpreted"
    assert data["interpretedOp"]["type"] == "caption"
    assert data["interpretedOp"]["params"]["text"] == "Hemen kes ve izle"


def test_f2_second_inflections():
    """F-2: FIRST_N_RE ve SINGLE_SEC_RE saniye\\w* eklerini tanır."""
    # 1. "ilk 3 saniyede 'X' altyazısı göster" -> caption 0–3000 ms
    r1 = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "ilk 3 saniyede 'X' altyazısı göster"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["status"] == "interpreted"
    assert d1["interpretedOp"]["type"] == "caption"
    assert d1["interpretedOp"]["startTimeMs"] == 0
    assert d1["interpretedOp"]["endTimeMs"] == 3000
    assert d1["interpretedOp"]["params"]["text"] == "X"

    # 2. "ilk 5 saniyenin hızını 2x yap" -> speed 0–5000 ms, 2.0
    r2 = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "ilk 5 saniyenin hızını 2x yap"},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["status"] == "interpreted"
    assert d2["interpretedOp"]["type"] == "speed"
    assert d2["interpretedOp"]["startTimeMs"] == 0
    assert d2["interpretedOp"]["endTimeMs"] == 5000
    assert d2["interpretedOp"]["params"]["speedFactor"] == 2.0

    # 3. "ilk 3 saniyesini kes" -> trim 0–3000 ms
    r3 = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "ilk 3 saniyesini kes"},
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["status"] == "interpreted"
    assert d3["interpretedOp"]["type"] == "trim"
    assert d3["interpretedOp"]["startTimeMs"] == 0
    assert d3["interpretedOp"]["endTimeMs"] == 3000


def test_f3_caption_quotes_decoupled_from_range():
    """F-3 / A-1: Tırnak içindeki sayılar zaman aralığı sayılmaz, metin korunur."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "'3 ile 5 arası indirim' altyazısı ekle"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "interpreted"
    assert data["interpretedOp"]["type"] == "caption"
    assert data["interpretedOp"]["params"]["text"] == "3 ile 5 arası indirim"
    # Aralık tırnak içinden okunmamalı (varsayılan 2000-6000 ms kalmalı, 3000-5000 DEĞİL)
    assert data["interpretedOp"]["startTimeMs"] == 2000
    assert data["interpretedOp"]["endTimeMs"] == 6000


# ==============================================================================
# CB-2: Çakışan eylemler, eylemsiz komut ve sebep kodları
# ==============================================================================


def test_cb2_multiple_actions_conflict():
    """CB-2: Birden fazla eylem sözcüğü -> failed, MULTIPLE_ACTIONS, işlem yok."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "altyazı ekle ve 3 ile 7 arasını kes"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "failed"
    assert data["interpretedOp"] is None
    assert data["failureCode"] == "MULTIPLE_ACTIONS"
    assert isinstance(data["failureReason"], str)
    assert len(data["failureReason"]) > 0
    assert "Birden fazla eylem" in data["failureReason"]


def test_cb2_no_action_fails_with_code():
    """CB-2: Eylem sözcüğü yoksa -> failed, NO_ACTION, Türkçe sebep metni."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "Harika bir gün ve güzel bir manzara"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "failed"
    assert data["interpretedOp"] is None
    assert data["failureCode"] == "NO_ACTION"
    assert isinstance(data["failureReason"], str)
    assert len(data["failureReason"]) > 0
    assert "eylem sözcüğü" in data["failureReason"]


# ==============================================================================
# CB-3: Aralık söyleyişleri ve ondalık aralık yasağı
# ==============================================================================


@pytest.mark.parametrize(
    "phrase",
    [
        "3 ile 7 arası",
        "3-7",
        "3'ten 7'ye kadar",
        "3’den 7'e",
        "3. saniyeden 7. saniyeye kadar",
    ],
)
@pytest.mark.parametrize(
    ("action_suffix", "expected_type"),
    [
        ("kırp", "trim"),
        ("'Test' altyazısı koy", "caption"),
        ("b-roll ekle", "b_roll"),
        ("hızı 2x yap", "speed"),
    ],
)
def test_cb3_range_phrases_parametric(phrase: str, action_suffix: str, expected_type: str):
    """CB-3: Yaygın 5 aralık kalıbı kesme, altyazı, b-roll ve hız işlemlerinde 3000–7000 üretir."""
    transcript = f"{phrase} {action_suffix}"
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": transcript},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "interpreted", f"Failed on: {transcript}"
    assert data["interpretedOp"]["type"] == expected_type
    assert data["interpretedOp"]["startTimeMs"] == 3000
    assert data["interpretedOp"]["endTimeMs"] == 7000


def test_cb3_decimal_range_rejected():
    """CB-3: Ondalıklı aralıklar yanlış okunmaz, DECIMAL_RANGE ile reddedilir."""
    for transcript in [
        "1,5 ile 3 arası kırp",
        "1.5-3 arasını kes",
        "1,5'ten 7'ye kadar kes",
        "1,5. saniyeden 7. saniyeye kadar kes",
        "ilk 1,5 saniyeye 'X' altyazısı ekle",
    ]:
        response = client.post(
            "/api/v1/editor/voice-command",
            json={"rawTranscript": transcript},
        )
        assert response.status_code == 200, f"Failed on: {transcript}"
        data = response.json()
        assert data["status"] == "failed", f"Failed on: {transcript}"
        assert data["interpretedOp"] is None
        assert data["failureCode"] == "DECIMAL_RANGE", f"Expected DECIMAL_RANGE on: {transcript}, got {data.get('failureCode')}"
        assert isinstance(data["failureReason"], str)
        assert len(data["failureReason"]) > 0
        assert "Ondalıklı zaman aralıkları" in data["failureReason"]


# ==============================================================================
# CB-4: Geçersiz zaman aralıkları (bitiş <= başlangıç, ilk 0)
# ==============================================================================


@pytest.mark.parametrize(
    "transcript",
    [
        "ilk 0 saniyeyi kes",
        "7 ile 3 arasını kes",
        "5 ile 5 arası kırp",
    ],
)
def test_cb4_invalid_range_rejected(transcript: str):
    """CB-4: Geçersiz zaman aralığı 200 status, failed ve INVALID_RANGE kodu döndürür."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": transcript},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "failed"
    assert data["interpretedOp"] is None
    assert data["failureCode"] == "INVALID_RANGE"
    assert isinstance(data["failureReason"], str)
    assert len(data["failureReason"]) > 0
    assert "Geçersiz zaman aralığı" in data["failureReason"]


def test_f6_speed_ambiguous_and_missing_range():
    """F-6: SPEED_AMBIGUOUS ve MISSING_RANGE durumları koda özgü mesajlarla test edilir."""
    # 1. SPEED_AMBIGUOUS: birden fazla hız katsayısı
    res_speed = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "hızı 2x ve 3 kat yap"},
    )
    assert res_speed.status_code == 200
    d_speed = res_speed.json()
    assert d_speed["status"] == "failed"
    assert d_speed["interpretedOp"] is None
    assert d_speed["failureCode"] == "SPEED_AMBIGUOUS"
    assert "Birden fazla hız katsayısı" in d_speed["failureReason"]

    # 2. MISSING_RANGE: kesme işleminde aralık yok
    res_trim = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "videoyu kes"},
    )
    assert res_trim.status_code == 200
    d_trim = res_trim.json()
    assert d_trim["status"] == "failed"
    assert d_trim["interpretedOp"] is None
    assert d_trim["failureCode"] == "MISSING_RANGE"
    assert "zaman aralığı belirtilmelidir" in d_trim["failureReason"]


# ==============================================================================
# CB-5: Hız katsayısı kuralları ve aralık sınırları (0.25 – 4.0)
# ==============================================================================


@pytest.mark.parametrize(
    ("transcript", "expected_factor"),
    [
        ("hızı 0.25 yap", 0.25),
        ("hızı 0,25x yap", 0.25),
        ("hızı 4 kat yap", 4.0),
        ("hızı 4.0x yap", 4.0),
        ("hızı 1,5 kat hızlandır", 1.5),
        ("hızı 2x yap", 2.0),
    ],
)
def test_cb5_valid_speed_factors(transcript: str, expected_factor: float):
    """CB-5: 0.25 ve 4.0 dahil geçerli hız katsayıları kabul edilir."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": transcript},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "interpreted"
    assert data["interpretedOp"]["type"] == "speed"
    assert data["interpretedOp"]["params"]["speedFactor"] == expected_factor


@pytest.mark.parametrize(
    "transcript",
    [
        "hızı 0.24 yap",
        "hızı 4.01 yap",
        "hızı 0 yap",
        "hızı 100x yap",
    ],
)
def test_cb5_speed_out_of_range(transcript: str):
    """CB-5: Sınır dışı hız katsayısı SPEED_OUT_OF_RANGE kodu döndürür ve metinde 0,25 ve 4 geçer."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": transcript},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "failed"
    assert data["interpretedOp"] is None
    assert data["failureCode"] == "SPEED_OUT_OF_RANGE"
    assert "0,25" in data["failureReason"]
    assert "4" in data["failureReason"]


def test_cb5_ranged_speed_command():
    """CB-5: '20. saniyeden 25. saniyeye kadar hızı 2x yap' -> 20000–25000 ms, 2.0x."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "20. saniyeden 25. saniyeye kadar hızı 2x yap"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "interpreted"
    assert data["interpretedOp"]["type"] == "speed"
    assert data["interpretedOp"]["startTimeMs"] == 20000
    assert data["interpretedOp"]["endTimeMs"] == 25000
    assert data["interpretedOp"]["params"]["speedFactor"] == 2.0


def test_cb5_range_numbers_not_speed_factor():
    """CB-5 / G-1: Zaman aralığı sayıları hız katsayısıyla karışmaz."""
    # 1. "3 ile 7 arası hızı 2 yap" ("x" yok) -> 3000-7000, 2.0
    r1 = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "3 ile 7 arası hızı 2 yap"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["status"] == "interpreted"
    assert d1["interpretedOp"]["type"] == "speed"
    assert d1["interpretedOp"]["startTimeMs"] == 3000
    assert d1["interpretedOp"]["endTimeMs"] == 7000
    assert d1["interpretedOp"]["params"]["speedFactor"] == 2.0

    # 2. "ilk 10 saniyeyi hızlandır" (kat/x/sayı yok) -> 0-10000, 1.5
    r2 = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "ilk 10 saniyeyi hızlandır"},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["status"] == "interpreted"
    assert d2["interpretedOp"]["type"] == "speed"
    assert d2["interpretedOp"]["startTimeMs"] == 0
    assert d2["interpretedOp"]["endTimeMs"] == 10000
    assert d2["interpretedOp"]["params"]["speedFactor"] == 1.5

    # 3. "20. saniyeden 25. saniyeye kadar hızı 2 yap" ("x" yok) -> 20000-25000, 2.0
    r3 = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "20. saniyeden 25. saniyeye kadar hızı 2 yap"},
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["status"] == "interpreted"
    assert d3["interpretedOp"]["type"] == "speed"
    assert d3["interpretedOp"]["startTimeMs"] == 20000
    assert d3["interpretedOp"]["endTimeMs"] == 25000
    assert d3["interpretedOp"]["params"]["speedFactor"] == 2.0


# ==============================================================================
# PB-2: Mevcut doğru çalışan 6 komut ve geriye uyumluluk
# ==============================================================================


def test_pb2_existing_commands_preserved():
    """PB-2: Spec'teki 6 temel komut birebir aynı sonucu verir."""
    # 1. İlk 3 saniyedeki sessizliği at
    r1 = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "İlk 3 saniyedeki sessizliği at"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["status"] == "interpreted"
    assert d1["confidenceScore"] >= 0.8
    assert d1["interpretedOp"]["type"] == "trim"
    assert d1["interpretedOp"]["startTimeMs"] == 0
    assert d1["interpretedOp"]["endTimeMs"] == 3000
    assert d1["interpretedOp"]["params"] == {"action": "silence_removal"}

    # 2. 2. saniyeye 'X' altyazısı ekle
    r2 = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "2. saniyeye 'X' altyazısı ekle"},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["status"] == "interpreted"
    assert d2["interpretedOp"]["type"] == "caption"
    assert d2["interpretedOp"]["startTimeMs"] == 2000
    assert d2["interpretedOp"]["endTimeMs"] == 6000
    assert d2["interpretedOp"]["params"]["text"] == "X"

    # 3. Arkaya SaaS b-roll videosu ekle
    r3 = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "Arkaya SaaS b-roll videosu ekle"},
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["status"] == "interpreted"
    assert d3["interpretedOp"]["type"] == "b_roll"
    assert d3["interpretedOp"]["startTimeMs"] == 3000
    assert d3["interpretedOp"]["endTimeMs"] == 7000
    assert d3["interpretedOp"]["params"]["assetKey"] == "broll-stock-01"

    # 4. Hızı 1.5x yap
    r4 = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "Hızı 1.5x yap"},
    )
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["status"] == "interpreted"
    assert d4["interpretedOp"]["type"] == "speed"
    assert d4["interpretedOp"]["startTimeMs"] == 0
    assert d4["interpretedOp"]["endTimeMs"] == 15000
    assert d4["interpretedOp"]["params"]["speedFactor"] == 1.5

    # 5. Sayısız hız komutu: Videoyu hızlandır -> 1.5x
    r5 = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "Videoyu hızlandır"},
    )
    assert r5.status_code == 200
    d5 = r5.json()
    assert d5["status"] == "interpreted"
    assert d5["interpretedOp"]["type"] == "speed"
    assert d5["interpretedOp"]["startTimeMs"] == 0
    assert d5["interpretedOp"]["endTimeMs"] == 15000
    assert d5["interpretedOp"]["params"]["speedFactor"] == 1.5

    # 6. Eylem sözcüğü olmayan cümle -> failed, confidence < 0.5
    r6 = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "Bugün hava çok güzel"},
    )
    assert r6.status_code == 200
    d6 = r6.json()
    assert d6["status"] == "failed"
    assert d6["interpretedOp"] is None
    assert d6["confidenceScore"] < 0.5
