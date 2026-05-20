"""
Manga Project Store — In-memory storage for manga projects and chapters.

This is a development-phase store. In production, this should be replaced
with a proper database (PostgreSQL/SQLite).
"""

import uuid
import logging
from datetime import datetime, timezone
from typing import Optional

from ..schemas_manga import (
    MangaProject,
    MangaProjectCreateRequest,
    CharacterProfile,
    CharacterCreateRequest,
    PanelScript,
    ProjectStatus,
    LoRAStatus,
    MangaStyle,
)

from ..database import KVStore

logger = logging.getLogger(__name__)

# Persistent KV store
_projects = KVStore("projects", MangaProject)
_panel_scripts = KVStore("scripts", PanelScript)


def create_project(req: MangaProjectCreateRequest) -> MangaProject:
    """Create a new manga project."""
    project_id = f"proj_{uuid.uuid4().hex[:8]}"
    now = datetime.now(timezone.utc).isoformat()

    project = MangaProject(
        id=project_id,
        title=req.title,
        style=req.style,
        description=req.description,
        status=ProjectStatus.CREATED,
        characters=[],
        chapters=[],
        created_at=now,
    )
    _projects[project_id] = project
    logger.info(f"Created manga project: {project_id} — {req.title}")
    return project


def get_project(project_id: str) -> Optional[MangaProject]:
    """Get a project by ID."""
    return _projects.get(project_id)


def save_project(project: MangaProject) -> None:
    """Persist an updated project record."""
    _projects[project.id] = project


def list_projects() -> list[MangaProject]:
    """List all projects."""
    return list(_projects.values())


def add_character_to_project(project_id: str, req: CharacterCreateRequest) -> CharacterProfile:
    """Add a character profile to a project."""
    project = _projects.get(project_id)
    if not project:
        raise ValueError(f"Project {project_id} not found")

    char_id = f"char_{uuid.uuid4().hex[:6]}"
    trigger_word = req.trigger_word or f"char_{req.name.lower().replace(' ', '_')}"
    now = datetime.now(timezone.utc).isoformat()

    saved_reference_count = 0
    if req.reference_images_b64:
        from .character_bible import save_reference_images
        saved_reference_count = save_reference_images(char_id, req.reference_images_b64)

    profile = CharacterProfile(
        id=char_id,
        project_id=project_id,
        name=req.name,
        description=req.description,
        trigger_word=trigger_word,
        lora_status=LoRAStatus.PENDING,
        lora_path=None,
        reference_image_count=saved_reference_count,
        created_at=now,
    )

    project.characters.append(profile)
    project.status = ProjectStatus.CHARACTERS_SETUP

    save_project(project)
    logger.info(f"Added character '{req.name}' (id={char_id}) to project {project_id}")
    return profile


def get_characters(project_id: str) -> list[CharacterProfile]:
    """Get all characters for a project."""
    project = _projects.get(project_id)
    if not project:
        return []
    return project.characters


def save_panel_script(chapter_id: str, script: PanelScript, project_id: str) -> None:
    """Save a panel script and link it to the project."""
    _panel_scripts[chapter_id] = script

    project = _projects.get(project_id)
    if project and chapter_id not in project.chapters:
        project.chapters.append(chapter_id)
        if project.status == ProjectStatus.CREATED:
            project.status = ProjectStatus.SCRIPTING
        _projects[project_id] = project

    logger.info(f"Saved panel script for chapter {chapter_id} ({len(script.panels)} panels)")


def get_panel_script(chapter_id: str) -> Optional[PanelScript]:
    """Get a panel script by chapter ID."""
    return _panel_scripts.get(chapter_id)


def list_chapter_scripts(project_id: str) -> list[PanelScript]:
    """List all panel scripts for a project."""
    project = _projects.get(project_id)
    if not project:
        return []
    return [_panel_scripts[cid] for cid in project.chapters if cid in _panel_scripts]
