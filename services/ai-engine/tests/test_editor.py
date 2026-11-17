from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_voice_command_ac4_trim_silence():
    """AC-4: Voice command for silence trimming parses into trim TimelineOp."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "İlk 3 saniyedeki sessizliği at"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "interpreted"
    assert data["confidenceScore"] >= 0.8
    assert data["interpretedOp"] is not None
    assert data["interpretedOp"]["type"] == "trim"
    assert data["interpretedOp"]["startTimeMs"] == 0
    assert data["interpretedOp"]["endTimeMs"] == 3000


def test_voice_command_ac4_caption():
    """AC-4: Voice command for adding caption parses into caption TimelineOp."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "2. saniyeye 'Büyük İndirim' altyazısı ekle"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "interpreted"
    assert data["interpretedOp"]["type"] == "caption"
    assert data["interpretedOp"]["startTimeMs"] == 2000
    assert data["interpretedOp"]["params"]["text"] == "Büyük İndirim"


def test_voice_command_ac4_broll():
    """AC-4: Voice command for b-roll overlay."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "Arkaya SaaS b-roll videosu ekle"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "interpreted"
    assert data["interpretedOp"]["type"] == "b_roll"


def test_voice_command_ac4_speed():
    """AC-4: Voice command for speed alteration."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "Hızı 1.5x yap"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "interpreted"
    assert data["interpretedOp"]["type"] == "speed"
    assert data["interpretedOp"]["params"]["speedFactor"] == 1.5


def test_voice_command_unrecognized_fails_gracefully():
    """Unrecognized voice commands return status=failed with low confidence."""
    response = client.post(
        "/api/v1/editor/voice-command",
        json={"rawTranscript": "Bugün hava çok güzel"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "failed"
    assert data["interpretedOp"] is None
    assert data["confidenceScore"] < 0.5
