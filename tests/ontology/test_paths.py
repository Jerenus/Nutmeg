from pathlib import Path

from nutmeg.ontology.paths import OntologyPaths


def test_ontology_paths_derive_from_data_dir(tmp_path: Path) -> None:
    paths = OntologyPaths.from_data_dir(tmp_path / "data")
    assert paths.root == tmp_path / "data" / "ontology"
    assert paths.database == tmp_path / "data" / "ontology" / "ontology.db"
    assert paths.artifacts == tmp_path / "data" / "ontology" / "artifacts"


def test_ontology_paths_create_only_owned_directories(tmp_path: Path) -> None:
    paths = OntologyPaths.from_data_dir(tmp_path / "data")
    paths.ensure_directories()
    assert paths.root.is_dir()
    assert paths.artifacts.is_dir()
    assert not paths.database.exists()
