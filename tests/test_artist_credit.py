import pytest

from src.lib.artist_credit import parse_artist_credits


def _names(value, protected=()):
    return [(c.name, c.role, c.position) for c in parse_artist_credits(value, protected)]


def test_single_artist():
    assert _names("Adele") == [("Adele", "primary", 1)]


def test_blank_returns_empty():
    assert _names("") == []
    assert _names(None) == []
    assert _names("   ") == []


@pytest.mark.parametrize("marker", ["feat", "feat.", "ft", "ft.", "featuring"])
def test_feature_markers(marker):
    assert _names(f"Drake {marker} Future") == [
        ("Drake", "primary", 1),
        ("Future", "featured", 2),
    ]


def test_ampersand_collaboration():
    assert _names("A & B") == [
        ("A", "primary", 1),
        ("B", "primary", 2),
    ]


def test_ampersand_with_feature():
    assert _names("A & B feat. C") == [
        ("A", "primary", 1),
        ("B", "primary", 2),
        ("C", "featured", 3),
    ]


def test_featured_list_separators():
    assert _names("Denzel Curry feat. 6LACK, Rico Nasty, JID, Jasiah & Powers Pleasant") == [
        ("Denzel Curry", "primary", 1),
        ("6LACK", "featured", 2),
        ("Rico Nasty", "featured", 3),
        ("JID", "featured", 4),
        ("Jasiah", "featured", 5),
        ("Powers Pleasant", "featured", 6),
    ]


def test_featured_and_word_separator():
    assert _names("Young Thug feat. Gunna and Travis Scott") == [
        ("Young Thug", "primary", 1),
        ("Gunna", "featured", 2),
        ("Travis Scott", "featured", 3),
    ]


def test_protected_names_not_split():
    assert _names("Above & Beyond", ["Above & Beyond"]) == [
        ("Above & Beyond", "primary", 1)
    ]
    assert _names("Above & Beyond feat. Zoë Johnston", ["above & beyond"]) == [
        ("Above & Beyond", "primary", 1),
        ("Zoë Johnston", "featured", 2),
    ]
    assert _names("Bob Marley & The Wailers", ["Bob Marley & The Wailers"]) == [
        ("Bob Marley & The Wailers", "primary", 1)
    ]


def test_protected_only_applies_to_the_group():
    # Unprotected, the band is split.
    assert _names("Above & Beyond") == [
        ("Above", "primary", 1),
        ("Beyond", "primary", 2),
    ]


def test_deduplication_preserves_first_role():
    credits = parse_artist_credits("A & A feat. A")
    assert [(c.name, c.role) for c in credits] == [("A", "primary")]


def test_trailing_punctuation_trimmed():
    assert _names("Travis Scott.") == [("Travis Scott", "primary", 1)]
    assert _names("J. Cole") == [("J. Cole", "primary", 1)]
