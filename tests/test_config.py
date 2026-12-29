import json

from easytube.core.config import Settings, load_settings, save_settings


def test_crea_archivo_si_no_existe(tmp_path):
    path = tmp_path / "settings.json"
    settings = load_settings(path)
    assert path.exists()
    assert settings.audio_format == "opus"


def test_ignora_llaves_viejas_o_desconocidas(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({
        "audio_format": "mp3",
        "output_template": "~/Música/%(title)s.%(ext)s",  # llave de EasyTube 1
        "playlist_mode": True,  # estado temporal que ya no se guarda
    }), encoding="utf-8")
    settings = load_settings(path)
    assert settings.audio_format == "mp3"
    assert not hasattr(settings, "output_template")


def test_corrige_valores_invalidos(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"audio_format": "aac", "video_max_height": 999,
                                "audio_quality": 42}), encoding="utf-8")
    settings = load_settings(path)
    assert settings.audio_format == "opus"
    assert settings.video_max_height == 1080
    assert settings.audio_quality == 0


def test_json_danado_se_respalda(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{ esto no es json", encoding="utf-8")
    settings = load_settings(path)
    assert settings == Settings()
    assert (tmp_path / "settings.json.bak").exists()


def test_guardar_y_cargar(tmp_path):
    path = tmp_path / "settings.json"
    save_settings(Settings(audio_format="flac", music_dir=str(tmp_path)), path)
    loaded = load_settings(path)
    assert loaded.audio_format == "flac"
    assert loaded.music_dir == str(tmp_path)
