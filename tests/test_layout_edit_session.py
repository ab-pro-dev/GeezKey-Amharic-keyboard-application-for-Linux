import copy

from geezkey.app.assignments_page import LayoutEditSession

BASE_LAYOUT = {
    "schema_version": 1,
    "name": "Edit Test Layout",
    "description": "Layout for testing editing session",
    "layers": {
        "base": {
            "KEY_A": "ሀ",
        },
        "shift": {
            "KEY_A": "ሃ",
        },
    },
}


def test_layout_edit_session_valid_assignment_applied():
    session = LayoutEditSession(BASE_LAYOUT)
    assert session.has_unsaved_changes() is False

    errors = session.set_assignment("KEY_B", "base", "ለ")
    assert errors == []
    assert session.has_unsaved_changes() is True

    curr = session.get_current()
    assert curr["layers"]["base"]["KEY_B"] == "ለ"
    assert curr["layers"]["base"]["KEY_A"] == "ሀ"


def test_layout_edit_session_invalid_char_rejected_and_state_unchanged():
    session = LayoutEditSession(BASE_LAYOUT)
    initial_copy = session.get_current()

    # Two characters is invalid
    errors = session.set_assignment("KEY_B", "base", "ሁለ")
    assert len(errors) > 0
    assert session.has_unsaved_changes() is False
    assert session.get_current() == initial_copy

    # Whitespace is invalid
    errors_ws = session.set_assignment("KEY_B", "base", " ")
    assert len(errors_ws) > 0
    assert session.has_unsaved_changes() is False
    assert session.get_current() == initial_copy


def test_layout_edit_session_clearing_assignment():
    session = LayoutEditSession(BASE_LAYOUT)
    assert "KEY_A" in session.get_current()["layers"]["base"]

    errors = session.set_assignment("KEY_A", "base", None)
    assert errors == []
    assert session.has_unsaved_changes() is True
    assert "KEY_A" not in session.get_current()["layers"]["base"]


def test_layout_edit_session_has_unsaved_changes_transitions():
    session = LayoutEditSession(BASE_LAYOUT)
    # false initially
    assert session.has_unsaved_changes() is False

    # false -> true on edit
    errors = session.set_assignment("KEY_C", "base", "መ")
    assert errors == []
    assert session.has_unsaved_changes() is True

    # true -> false on discard
    session.discard_changes()
    assert session.has_unsaved_changes() is False
    assert "KEY_C" not in session.get_current()["layers"]["base"]


def test_layout_edit_session_multiple_edits_accumulate():
    session = LayoutEditSession(BASE_LAYOUT)
    session.set_assignment("KEY_B", "base", "ለ")
    session.set_assignment("KEY_C", "base", "መ")
    session.set_assignment("KEY_B", "shift", "ሉ")

    curr = session.get_current()
    assert curr["layers"]["base"]["KEY_B"] == "ለ"
    assert curr["layers"]["base"]["KEY_C"] == "መ"
    assert curr["layers"]["shift"]["KEY_B"] == "ሉ"
    assert session.has_unsaved_changes() is True


def test_layout_edit_session_duplicate_char_warning_not_blocking():
    session = LayoutEditSession(BASE_LAYOUT)
    # KEY_A has "ሀ" on base layer. Assigning "ሀ" to KEY_B produces a duplicate warning,
    # but validate_layout() treats duplicates as warnings, not blocking errors.
    errors = session.set_assignment("KEY_B", "base", "ሀ")
    assert errors == []
    assert session.has_unsaved_changes() is True
    assert session.get_current()["layers"]["base"]["KEY_B"] == "ሀ"


def test_layout_edit_session_rejects_disallowed_keys():
    session = LayoutEditSession(BASE_LAYOUT)
    errors = session.set_assignment("KEY_ENTER", "base", "ለ")
    assert len(errors) > 0
    assert any("not an allowed" in e for e in errors)
    assert session.has_unsaved_changes() is False


def test_layout_edit_session_deep_copy_isolation():
    original = copy.deepcopy(BASE_LAYOUT)
    session = LayoutEditSession(original)

    # Mutating original does not change session
    original["layers"]["base"]["KEY_A"] = "ቀ"
    assert session.get_current()["layers"]["base"]["KEY_A"] == "ሀ"

    # Mutating returned dict from get_current does not change internal session
    curr = session.get_current()
    curr["layers"]["base"]["KEY_A"] = "በ"
    assert session.get_current()["layers"]["base"]["KEY_A"] == "ሀ"
