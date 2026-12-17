from src.lib.genre_credit import parse_genres


def test_parse_genres_splits_common_separators():
    assert parse_genres("Pop / Rock") == ["Pop", "Rock"]
    assert parse_genres("Rock; Indie") == ["Rock", "Indie"]
    assert parse_genres("Hip-Hop, Rap | Trap") == ["Hip-Hop", "Rap", "Trap"]
    assert parse_genres(["Pop / Soul", "Funk"]) == ["Pop", "Soul", "Funk"]


def test_parse_genres_dedupes_case_insensitively_preserving_first():
    assert parse_genres("Rock / rock / POP / Pop") == ["Rock", "POP"]


def test_parse_genres_keeps_ampersand_names_intact():
    assert parse_genres("R&B; Rock & Roll") == ["R&B", "Rock & Roll"]


def test_parse_genres_handles_empty_input():
    assert parse_genres(None) == []
    assert parse_genres("") == []
    assert parse_genres(["  ", None, "Pop"]) == ["Pop"]
