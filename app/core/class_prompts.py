"""Project vocabulary and local YOLOE text inference. No model imports in Qt."""
import os
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "AutoAnnotationModels"
CHECKPOINT = ASSETS / "yoloe-26m-seg.pt"
ENCODER = ASSETS / "mobileclip2_b.ts"


def prompt_rows(store):
    with store.connection() as db:
        return db.execute("""SELECT c.id,c.name,COALESCE(p.prompt,c.name)
            FROM classes c LEFT JOIN class_prompts p ON p.class_id=c.id ORDER BY c.id""").fetchall()


def validate(rows):
    if not rows:
        raise ValueError("Add a project class before searching.")
    normalized = [" ".join(text.split()).casefold() for _, _, text in rows]
    if not all(normalized) or len(set(normalized)) != len(rows):
        raise ValueError("Enter a different nonempty prompt for each class.")


def save_prompts(store, rows):
    validate(rows)
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        check_classes(db, rows)
        db.executemany("INSERT OR REPLACE INTO class_prompts VALUES(?,?)",
                       [(key, prompt.strip()) for key, _, prompt in rows])


def check_classes(db, rows):
    if db.execute("SELECT id,name FROM classes ORDER BY id").fetchall() != [
            (key, name) for key, name, _ in rows]:
        raise ValueError("Class changed elsewhere. Reopen the project.")


def resolve_prompts(store, overrides):
    rows = prompt_rows(store)
    changes = {}
    for option in overrides:
        key, sep, value = option.partition("=")
        if not sep or not key.isdecimal() or int(key) in changes:
            raise ValueError("Use --prompt ID=TEXT once per project class ID.")
        changes[int(key)] = value.strip()
    result = [(key, name, changes.pop(key, text)) for key, name, text in rows]
    if changes:
        raise ValueError("Unknown project class ID.")
    validate(result)
    return result


def check_assets():
    if not all(p.is_file() and p.stat().st_size for p in (CHECKPOINT, ENCODER)):
        raise ValueError("Place yoloe-26m-seg.pt and mobileclip2_b.ts in AutoAnnotationModels.")


def prompted_model(project, rows):
    check_assets()
    os.environ["YOLO_OFFLINE"] = "true"
    os.environ["YOLO_AUTOINSTALL"] = "false"
    os.environ.setdefault("YOLO_CONFIG_DIR", str(project.root / "runs" / ".config"))
    try:
        from clip import clip
    except ImportError as exc:
        raise ValueError("Install the Ultralytics CLIP tokenizer as described in README.") from exc
    import torch
    from ultralytics import YOLOE
    from ultralytics.nn.text_model import MobileCLIPTS

    device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
    model = YOLOE(str(CHECKPOINT)).to(device)
    prompts = [text for _, _, text in rows]
    # Reject prompts that tokenize identically or exceed the encoder context.
    try:
        tokens = clip.tokenize(prompts, truncate=False)
    except RuntimeError as exc:
        raise ValueError("Shorten the class prompts.") from exc
    if len(tokens.unique(dim=0)) != len(rows):
        raise ValueError("Enter a different nonempty prompt for each class.")
    # Ultralytics 8.4.260 accepts a preloaded encoder through this cache.
    model.model.clip_model = MobileCLIPTS(device, weight=str(ENCODER))
    try:
        embeddings = model.model.get_text_pe(prompts, cache_clip_model=True)
    finally:
        del model.model.clip_model
    model.set_classes(prompts, embeddings)
    return model
