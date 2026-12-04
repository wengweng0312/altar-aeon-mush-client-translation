"""Regression for the production place-name registry and structured callers."""

import importlib.util
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKER_PATH = ROOT / "src/mush-z/worlds/plugins/translation_bridge/translation_worker.py"
SPEC = importlib.util.spec_from_file_location("location_registry_worker", WORKER_PATH)
worker = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(worker)


def main():
    with tempfile.TemporaryDirectory() as directory:
        worker.CACHE_DB = Path(directory) / "cache.sqlite3"
        worker.CACHE_CONNECTION = None
        worker.CACHE_DISABLED = False
        worker.PHRASE_GLOSSARY = None
        calls = []
        translations = {
            "A large wooden cabin": "一座大型木屋",
            "Astraeus": "阿斯特賴俄斯",
            "The Ranger Strag": "遊俠斯特拉格",
            "A Twinkle in Her Eye Jewelry and Lapidary": "眼眸閃耀珠寶與寶石工坊",
            "Dream realm": "夢境領域",
        }

        original_translate_piece = worker.translate_piece

        def fake_translate_piece(source, _config, **_kwargs):
            calls.append(source)
            return translations[source]

        worker.translate_piece = fake_translate_piece
        config = {
            "translation_cache_enabled": True,
            "translation_cache_version": 13,
            "source_language": "en",
            "target_language": "zh-TW",
        }
        try:
            # Reviewed Ranger's Guild names bypass every observed model error.
            source = "Fort Ironcliff Ranger's Guild"
            assert worker.translate_place_name(source, config, "where") == "鐵堡壘遊俠公會"
            assert calls == []
            assert worker.translate_place_name(source, config, "room_title") == "鐵堡壘遊俠公會"
            assert calls == []

            # This real LMT failure must always resolve to the reviewed room
            # name, even after the player clears a recently learned name.
            barracks = "Dwarven barracks"
            assert worker.translate_place_name(barracks, config, "room_title") == "矮人兵營"
            assert calls == []

            # An unseen ordinary place is translated once, then shared by
            # where and the later room title.
            cabin = "A large wooden cabin"
            assert worker.translate_place_name(cabin, config, "where") == "一座大型木屋"
            assert worker.translate_place_name(cabin, config, "room_title") == "一座大型木屋"
            assert calls.count(cabin) == 1

            shop = "A Twinkle in Her Eye Jewelry and Lapidary - http://alteraeon.com:8080/shops/53467"
            assert worker.translate_place_name(shop, config, "room_title") == (
                "眼眸閃耀珠寶與寶石工坊 - http://alteraeon.com:8080/shops/53467"
            )
            assert calls.count("A Twinkle in Her Eye Jewelry and Lapidary") == 1

            where = "The Ranger Strag -> Fort Ironcliff Ranger's Guild"
            assert worker.is_where_location_row(where)
            assert worker.translate_where_location_row(where, config) == (
                "遊俠斯特拉格 -> 鐵堡壘遊俠公會"
            )

            quest = "Location:    Fort Ironcliff Ranger's Guild"
            assert worker.translate_quest_structured_block(quest, config) == (
                "地點：鐵堡壘遊俠公會"
            )

            worker.place_name_put("Dream realm 2", "夢境二部曲", "old_model", config)
            numbered_quest = (
                "Quest Name: Dream trial\nLocation: Dream realm 2\nArea Level: 28"
            )
            original_semantic = worker.translate_semantic_units
            worker.translate_semantic_units = lambda units, *_: "夢境試煉"
            try:
                assert worker.translate(numbered_quest, config) == (
                    "任務名稱：夢境試煉\n地點：夢境領域 2\n區域等級：28"
                )
            finally:
                worker.translate_semantic_units = original_semantic
            assert worker.translate_place_name("Dream realm 03", config, "where") == "夢境領域 03"
            assert calls.count("Dream realm") == 1
            assert "Dream realm 2" not in calls

            # Ctrl+Shift+Delete removes the canonical place implicated by a
            # recent whole-sentence row so the player can choose a new name.
            worker.cache_put(where, "遊俠斯特拉格 -> 鐵堡壘遊俠公會", config)
            assert worker.place_name_get(source) == "鐵堡壘遊俠公會"
            worker.clear_recent_translation_cache(1)
            assert worker.place_name_get(source) is None
            assert worker.translate_place_name(source, config, "room_title") == "鐵堡壘遊俠公會"
            assert calls.count(source) == 0
            assert calls.count(barracks) == 0

            # Ordinary prose is never treated as a where row/place boundary.
            assert not worker.is_where_location_row(
                "The ranger walks past a guild banner while talking about the road."
            )
        finally:
            worker.translate_piece = original_translate_piece
            if worker.CACHE_CONNECTION is not None:
                worker.CACHE_CONNECTION.close()
                worker.CACHE_CONNECTION = None

    print(
        "LOCATION_NAME_REGISTRY_OK where_before_room=yes quest_location=yes "
        "ranger_guild=reviewed clear_recent=yes prose_rejected=yes"
    )


if __name__ == "__main__":
    main()
