import pytest

from relationship_explorer.clip_vs_creator import Span, load_labels, score_video


def spans(*rows):
    return [Span(start_s=a, end_s=b, role=r) for a, b, r in rows]


def test_perfect_transcript_scores_one():
    labels = spans((0, 30, "creator"), (30, 60, "clip"))
    result = score_video(labels, labels)
    assert result.correct_share == 1.0
    assert result.labeled_s == 60
    assert result.median_split_offset_s == 0


def test_partly_wrong_and_missing_time():
    labels = spans((0, 40, "creator"), (40, 100, "clip"))
    # 0-40 right; 40-50 called creator (wrong); 50-80 right; 80-100 not transcribed (wrong).
    predicted = spans((0, 50, "creator"), (50, 80, "clip"))
    result = score_video(labels, predicted)
    assert result.labeled_s == 100
    assert result.correct_s == 40 + 30
    assert result.correct_share == pytest.approx(0.7)
    assert result.untranscribed_s == 20
    assert result.transcribed_correct_share == pytest.approx(70 / 80)  # wrong speaker only, pauses aside
    assert result.median_split_offset_s == 10  # label split at 40, predicted split at 50


def test_unlabeled_time_is_not_scored():
    labels = spans((10, 20, "clip"))
    predicted = spans((0, 30, "clip"))
    assert score_video(labels, predicted).correct_share == 1.0


def test_no_predicted_split_gives_none():
    labels = spans((0, 10, "creator"), (10, 20, "clip"))
    predicted = spans((0, 20, "creator"))
    assert score_video(labels, predicted).median_split_offset_s is None


def test_load_labels_groups_by_video(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_text("video_id,start,end,role\nv1,00:00,00:30,creator\nv1,00:30,01:00,clip\nv2,00:05,00:09,clip\n")
    labels = load_labels(path)
    assert set(labels) == {"v1", "v2"}
    assert labels["v1"][1] == Span(start_s=30, end_s=60, role="clip")


@pytest.mark.parametrize(
    "rows",
    [
        "v1,00:30,00:10,clip\n",  # ends before it starts
        "v1,00:00,00:30,narrator\n",  # unknown role
        "v1,00:00,00:30,clip\nv1,00:20,00:40,creator\n",  # overlap
    ],
)
def test_load_labels_rejects_bad_rows(tmp_path, rows):
    path = tmp_path / "labels.csv"
    path.write_text("video_id,start,end,role\n" + rows)
    with pytest.raises(ValueError):
        load_labels(path)
