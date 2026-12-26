"""Live English, Kazakh and Russian text bindings. User data stays outside the catalog."""
from PySide6.QtWidgets import QAbstractButton, QLabel, QLineEdit, QWidget

from app.gui.russian import RU


RU_COUNTS = {
    "{0} images": ("изображение", "изображения", "изображений"),
    "{0} boxes": ("рамка", "рамки", "рамок"),
    "{0} classes": ("класс", "класса", "классов"),
    "{0} frames": ("кадр", "кадра", "кадров"),
}


def tr(widget, source, *values):
    language = widget.window().property("uiLanguage")
    if language == "ru" and source in RU_COUNTS and values:
        n = int(values[0])
        form = 2 if 11 <= n % 100 <= 14 else 0 if n % 10 == 1 else 1 if 2 <= n % 10 <= 4 else 2
        return f"{n} {RU_COUNTS[source][form]}"
    catalog = CATALOGS.get(language, {})
    text = catalog.get(source, source)
    return text.format(*values) if values else text


def say(label, source, *values):
    """Retain the template so changing language can redraw a status in place."""
    label.ui_message = (source, values)
    label.setText(tr(label, source, *values))


def quantity(widget, number, singular, plural):
    return tr(widget, singular if number == 1 else plural, number)


class Bindings:
    """Capture fixed captions once, before a project supplies any names or paths."""

    def __init__(self, root):
        self.entries = []
        for widget in root.findChildren(QWidget):
            if isinstance(widget, (QAbstractButton, QLabel)):
                self.add(widget, widget.text(), widget.setText)
            if isinstance(widget, QLineEdit):
                self.add(widget, widget.placeholderText(), widget.setPlaceholderText)
            self.add(widget, widget.toolTip(), widget.setToolTip)

    def add(self, widget, source, setter):
        if source in KK or source in RU:
            self.entries.append((widget, source, setter))

    def apply(self):
        for widget, source, setter in self.entries:
            if not hasattr(widget, "ui_message"):
                setter(tr(widget, source))


KK = {
    "Wait for the import to finish or cancel it.": "Импорт аяқталғанша күтіңіз немесе оны тоқтатыңыз.",
    "Select one or more images in the gallery.": "Галереядан бір немесе бірнеше сурет таңдаңыз.",
    "Move to or before the Out marker to set In.": "Басталуын белгілеу үшін аяқталу кадрына немесе одан бұрынғы кадрға өтіңіз.",
    "Move to or after the In marker to set Out.": "Аяқталуын белгілеу үшін бастапқы кадрға немесе одан кейінгі кадрға өтіңіз.",
    "No edits to undo on this frame.": "Бұл кадрда болдырмайтын өзгеріс жоқ.",
    "Undo an edit on this frame first.": "Алдымен осы кадрдағы өзгерісті болдырмаңыз.",
    "Already at the first frame.": "Бұл бірінші кадр.",
    "Already at the last frame.": "Бұл соңғы кадр.",
    "Add or select a class first.": "Алдымен санат қосыңыз немесе таңдаңыз.",
    "Accept the suggestion first or select an existing box.": "Алдымен ұсынысты қабылдаңыз немесе бар жақтауды таңдаңыз.",
    "Select a box on this frame.": "Осы кадрдағы жақтауды таңдаңыз.",
    "Use Reject to remove a suggestion.": "Ұсынысты жою үшін оны қабылдамаңыз.",
    "Track boxes cannot be reclassified individually.": "Тректегі жеке жақтаудың санатын өзгертуге болмайды. Трекке кірмейтін жақтауды таңдаңыз.",
    "Add another class first.": "Алдымен тағы бір санат қосыңыз.",
    "Select an existing track or set a keyframe first.": "Бар тректі таңдаңыз немесе алдымен тірек кадрды белгілеңіз.",
    "Start training first.": "Алдымен оқытуды бастаңыз.",
    "Wait for training to finish or stop it.": "Оқыту аяқталғанша күтіңіз немесе оны тоқтатыңыз.",
    "Wait for export to finish or cancel it.": "Экспорт аяқталғанша күтіңіз немесе оны тоқтатыңыз.",
    "Wait for auto-annotation to finish or cancel it.": "Автобелгілеу аяқталғанша күтіңіз немесе оны тоқтатыңыз.",
    "ROS2 not found. Set up ROS2 and restart Vision Studio.": "ROS2 табылмады. ROS2 жүйесін баптап, Vision Studio бағдарламасын қайта іске қосыңыз.",
    "Start detection first.": "Алдымен анықтауды бастаңыз.",
    "Stop detection before changing settings.": "Баптауларды өзгертпес бұрын анықтауды тоқтатыңыз.",
    "Detection is already running. Stop it before restarting.": "Анықтау жүріп жатыр. Қайта бастау үшін алдымен оны тоқтатыңыз.",

    "Search only project classes": "Тек жоба санаттарын іздеу",
    "English prompt": "Ағылшынша сипаттама",
    "YOLOE uses short English descriptions best. Prompts are saved for this project. Class names stay unchanged.": "YOLOE үшін қысқа ағылшынша сипаттамалар тиімді. Олар жобада сақталады. Санат атаулары өзгермейді.",
    "Add a project class before searching.": "Алдымен жобаға санат қосыңыз.",
    "Enter a different nonempty prompt for each class.": "Әр санатқа бірегей сипаттама енгізіңіз. Бос қалдырмаңыз.",
    "Place yoloe-26m-seg.pt and mobileclip2_b.ts in AutoAnnotationModels.": "yoloe-26m-seg.pt және mobileclip2_b.ts файлдарын AutoAnnotationModels қалтасына салыңыз.",
    "Class changed. Reject this suggestion and search again.": "Санат өзгерді. Ұсынысты қабылдамай, іздеуді қайталаңыз.",
    "Text prompts · YOLOE-26 and Apple MobileCLIP 2": "Мәтіндік сипаттамалар · YOLOE-26 және Apple MobileCLIP 2",
    "Shorten the class prompts.": "Санат сипаттамаларын қысқартыңыз.",
    "Install the Ultralytics CLIP tokenizer as described in README.": "README нұсқаулығына сәйкес Ultralytics CLIP токенизаторын орнатыңыз.",

    "Available models": "Қолжетімді модельдер",
    "Third-party models and credits": "Сыртқы модельдер және авторлары",
    "Optional auto-annotation": "Қосымша автобелгілеу",
    "Experimental prompt-free model · Ultralytics 8.4.260. Review every suggestion.": "Нұсқаусыз жұмыс істейтін тәжірибелік модель · Ultralytics 8.4.260. Әр ұсынысты тексеріңіз.",
    "Experimental YOLOE model. Even high-confidence labels can be wrong. Check each box and class before accepting.": "YOLOE тәжірибелік моделі. Сенімділік жоғары болса да, санат қате болуы мүмкін. Қабылдамас бұрын әр жақтау мен санатты тексеріңіз.",
    "Original YOLOE research": "YOLOE бастапқы зерттеуінің авторлары",
    "YOLO26 paper": "YOLO26 мақаласының авторлары",
    "Implementation and checkpoint publisher": "Модель кодын және салмақтарын жариялаған ұйым",
    "License options": "Лицензия түрлері",
    "Third-party models and libraries have separate terms. Check your obligations before distribution.": "Сыртқы модельдер мен кітапханалардың лицензиялық шарттары бөлек. Таратпас бұрын міндеттемелеріңізді тексеріңіз.",

    "Project name": "Жоба атауы",
    "Parent folder": "Негізгі қалта",
    "New project folder": "Жаңа жобаның қалтасы",
    "Create": "Жасау",
    "Enter a project name.": "Жоба атауын енгізіңіз.",
    "Choose a valid folder name without reserved names, paths or trailing dots.": "Қалта атауына жолды немесе жүйелік атауды енгізбеңіз және соңына нүкте қоймаңыз.",
    "Choose an existing parent folder using its full path.": "Бар негізгі қалтаның толық жолын көрсетіңіз.",
    "This name is already in use. Choose another name or location.": "Бұл атау қолданыста. Басқа атау немесе қалта таңдаңыз.",
    "Cannot write to this folder. Choose another location.": "Бұл қалтаға жазу мүмкін емес. Басқа қалтаны таңдаңыз.",
    "Wait for the current task to finish.": "Ағымдағы тапсырманың аяқталуын күтіңіз.",
    "Could not create the project. {0}": "Жоба жасау мүмкін болмады. {0}",

    "Use a trained model to suggest boxes for review.": "Үйретілген модель арқылы тексеруге арналған жақтауларды ұсыну.",
    "Choose a trained .pt model. Only unlabeled images are scanned. Images awaiting review are excluded from export.": "Үйретілген .pt моделін таңдаңыз. Тек белгіленбеген суреттер өңделеді. Тексеруді күткен суреттер экспортқа кірмейді.",
    "All unlabeled images ({0})": "Барлық белгіленбеген суреттер ({0})",
    "Current image only": "Тек ағымдағы сурет",
    "Current image skipped: it has annotations, tracks or suggestions.": "Ағымдағы суретте белгілеулер, тректер немесе ұсыныстар бар, сондықтан ол өткізіледі.",
    "Scope": "Суреттер",
    "No unlabeled images available.": "Белгіленбеген суреттер жоқ.",
    "Project model": "Жоба моделі",

    "Automatic color from the first box you draw. Override it under Classes.":
        "Түс қолмен салған алғашқы жақтаудан алынады. Оны «Санаттар» бөлімінде өзгертуге болады.",
    "Video frame": "Бейне кадры",
    "Annotation frame": "Белгілеу кадры",
    "Yes": "Иә", "No": "Жоқ",
    "YOLO dataset (*.yaml *.yml)": "YOLO деректер жиыны (*.yaml *.yml)",
    "YOLO weights (*.pt)": "YOLO салмақтары (*.pt)",
    "Video (*.mp4 *.avi *.mov *.mkv *.webm *.m4v);;All files (*)": "Бейне (*.mp4 *.avi *.mov *.mkv *.webm *.m4v);;Барлық файлдар (*)",
    "Video (*.mp4 *.avi *.mov *.mkv *.webm *.m4v)": "Бейне (*.mp4 *.avi *.mov *.mkv *.webm *.m4v)",
    "Images (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff)": "Суреттер (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff)",
    "About": "Бағдарлама туралы", "College": "Колледж", "Region": "Өңір",
    "Logo unavailable": "Логотип жоқ", "Ubuntu": "Ubuntu",
    "No saved metrics": "Сақталған көрсеткіштер жоқ",
    "Previous run {0} · Exit status unknown. Console output was not saved.":
        "Алдыңғы оқыту {0} · Аяқталу күйі белгісіз. Консоль мәтіні сақталмаған.",
    "Previous run · No readable epoch metrics": "Алдыңғы оқыту · Оқылатын дәуір көрсеткіштері жоқ",
    "Last recorded epoch %v of %m": "Соңғы жазылған дәуір %v / %m",
    "Previous run · Epoch / Box loss / mAP50-95 / Precision / Recall / mAP50":
        "Алдыңғы оқыту · Дәуір / Жақтау қатесі / mAP50-95 / Дәлдік / Толықтық / mAP50",
    "Finishing training...": "Оқыту аяқталуда…",
    "Training  /  {0} · Estimating time remaining...": "Оқыту  /  {0} · Қалған уақыт есептелуде…",
    "Training  /  {0} · About {1} min {2} s remaining": "Оқыту  /  {0} · Шамамен {1} мин {2} с қалды",
    "Lower IoU suppresses duplicate boxes more aggressively but may hide genuinely overlapping objects.":
        "IoU мәнін азайту қайталанатын жақтауларды көбірек жояды, бірақ шын мәнінде қабаттасатын нысандарды да жасыруы мүмкін.",
    "Some filenames look like video frames without source links. Grouping only protects linked sources. Re-extract the same video with matching settings to try to restore links, or use independent videos.":
        "Кейбір файл атаулары бейнемен байланысы жоқ кадрларға ұқсайды. Топтау тек байланысы бар деректерге қолданылады. "
        "Байланыстарды қалпына келтіру үшін сол бейнеден бірдей баптаулармен кадрларды қайта шығарып көріңіз немесе тәуелсіз бейнелерді пайдаланыңыз.",
    "New folder name in {0}": "{0} ішіндегі жаңа қалтаның атауы",
    "Enter an unused folder name without a path.": "Жолды көрсетпей, бос қалта атауын енгізіңіз.",
    "Frames from the same video may cross splits and inflate scores.":
        "Бір бейненің кадрлары әртүрлі жиындарға түсіп, бағаларды жасанды түрде көтеруі мүмкін.",
    "Very small datasets or a single validation image make metrics unreliable.":
        "Деректер өте аз болса немесе тексеру үшін бір ғана сурет қолданылса, көрсеткіштер сенімсіз болады.",
    "Cannot determine video frame position.": "Бейне кадрының орнын анықтау мүмкін емес.",
    "Open recent": "Соңғылар",
    "Next unannotated": "Келесі белгіленбеген сурет",
    "The last project could not be opened. Choose its folder or another project.":
        "Соңғы жобаны ашу мүмкін болмады. Оның қалтасын немесе басқа жобаны таңдаңыз.",
    "Use in Detection": "Анықтауда пайдалану",
    "Force stop": "Мәжбүрлеп тоқтату",
    "GPU discovery failed. Check the PyTorch installation.": "GPU анықталмады. PyTorch орнатылуын тексеріңіз.",
    "Stopping after this epoch. Force stop may discard progress.":
        "Осы дәуірден кейін тоқтайды. Мәжбүрлеп тоқтатсаңыз, соңғы өзгерістер жоғалуы мүмкін.",
    "Could not request a safe stop. {0}": "Қауіпсіз тоқтату мүмкін болмады. {0}",
    "Missing from training: {0}": "Оқыту жиынында жоқ: {0}",
    "Missing from validation: {0}": "Тексеру жиынында жоқ: {0}",
    "Cannot verify the dataset version. Check the export folder.":
        "Деректер нұсқасын тексеру мүмкін емес. Экспорт қалтасын тексеріңіз.",
    "Project data changed since export. Export again to train on the latest edits.":
        "Экспорттан кейін жоба өзгерді. Соңғы өзгерістермен оқыту үшін қайта экспорттаңыз.",
    "Change class": "Санатты өзгерту",
    "A class with this name already exists.": "Мұндай атауы бар санат бұрыннан бар.",
    "Cannot read this image. Restore the original file or choose another frame.":
        "Суретті оқу мүмкін емес. Бастапқы файлды қалпына келтіріңіз немесе басқа кадрды таңдаңыз.",
    "Added {0} images  ·  {1} duplicates  ·  {2} unreadable ({3})":
        "{0} сурет қосылды  ·  {1} қайталанады  ·  {2} оқылмады ({3})",
    "Class changed elsewhere. Reopen the project.": "Санат басқа жерде өзгертілді. Жобаны қайта ашыңыз.",
    "Image changed elsewhere. Reopen the project.": "Сурет басқа жерде өзгертілді. Жобаны қайта ашыңыз.",
    "Graphite": "Графит", "Light": "Ашық", "Theme": "Тақырып", "Language": "Тіл",
    "Minimize": "Жиыру", "Maximize": "Үлкейту", "Restore": "Қалпына келтіру", "Close": "Жабу",
    "Collection": "Жинақ", "Annotation": "Белгілеу", "Export": "Экспорт",
    "Training": "Оқыту", "Detection": "Анықтау",
    "New project": "Жаңа жоба", "Open project": "Жобаны ашу", "Project": "Жоба",
    "Create a new project folder": "Жаңа жоба қалтасын жасау",
    "Open project folder": "Жоба қалтасын ашу",
    "Label images, train a model and detect objects in live video.":
        "Суреттерді белгілеп, модельді оқытыңыз. Тікелей бейнеден нысандарды анықтаңыз.",
    "Import photos or extract video frames": "Суреттерді қосу немесе бейнеден кадр алу",
    "Draw boxes and assign classes": "Нысандарды қоршап, санат тағайындау",
    "Split and save a training dataset": "Деректерді бөліп, оқытуға дайындау",
    "Track loss and mAP by epoch": "Әр дәуірдегі шығын мен mAP көрсеткішін бақылау",
    "Run a model on video or a camera": "Модельді бейнеде немесе камерада іске қосу",
    "Image collection": "Суреттер жинағы", "Import images": "Сурет қосу",
    "Import folder": "Қалта қосу", "Open video": "Бейнені ашу",
    "Create or open a project to begin.": "Бастау үшін жоба жасаңыз немесе ашыңыз.",
    "Import photos or open a video. Double-click a thumbnail to annotate.":
        "Сурет қосыңыз немесе бейнені ашыңыз. Белгілеу үшін суретті екі рет басыңыз.",
    "Cancel": "Бас тарту", "Stop": "Тоқтату", "Browse": "Таңдау",
    "All images": "Барлық суреттер", "Annotated": "Белгіленген", "Unannotated": "Белгіленбеген",
    "Delete selected": "Таңдалғанын жою", "Delete images": "Суреттерді жою",
    "Permanently delete {0} project images and their annotations?":
        "Жобадағы {0} сурет пен олардың белгілері біржола жойылсын ба?",
    "Deleted {0} images": "{0} сурет жойылды",
    "No images match this filter": "Сүзгіге сай сурет жоқ",
    "Drop images or folders here, or open a video to extract frames":
        "Суреттерді не қалталарды осында сүйреп әкеліңіз немесе кадр алу үшін бейнені ашыңыз",
    "{0} images   ·   {1} annotated   ·   {2} unannotated":
        "{0} сурет   ·   {1} белгіленген   ·   {2} белгіленбеген",
    "   ·   {0} missing": "   ·   {0} табылмады",
    "Set In and Out on the timeline. The estimate excludes duplicate checks.":
        "Басталу және аяқталу кадрларын таңдаңыз. Болжамға қайталанатын кадрлар да кіреді.",
    "Extracting frames...": "Кадрлар алынуда…", "Importing images...": "Суреттер қосылуда…",
    "Cancelling...": "Тоқтатылуда…", "Cancelled. No images added.": "Тоқтатылды. Суреттер қосылмады.",
    "Added {0} images  ·  Skipped {1} duplicates": "{0} сурет қосылды  ·  {1} қайталанған сурет өткізілді",
    "Collection failed: {0}": "Суреттерді қосу сәтсіз аяқталды: {0}",
    "Play range": "Ойнату", "Pause": "Кідірту", "Set In": "Басы", "Set Out": "Соңы",
    "Full video": "Толық бейне", "Extract frames": "Кадрларды алу", " seconds": " секунд",
    "1 frame": "1 кадр", "{0} frames": "{0} кадр",
    "Frame {0}   ·   In {1}   ·   Out {2}   ·   Estimated {3}":
        "Кадр {0}   ·   Басы {1}   ·   Соңы {2}   ·   Болжам {3}",
    "Could not restore the saved position": "Сақталған орынға оралу мүмкін болмады",
    "Could not decode frame {0}": "{0}-кадрды оқу мүмкін болмады",
    "Cannot save video range: {0}": "Бейне аралығын сақтау мүмкін болмады: {0}",
    "Cannot preview frame {0}": "{0}-кадрды көрсету мүмкін болмады",
    "Playback stopped before the Out marker": "Ойнату соңғы кадрға жетпей тоқтады",
    "Video has no readable frame rate or duration.": "Бейненің кадр жиілігі немесе ұзақтығы анықталмады.",
    "Open a project folder to start": "Бастау үшін жоба қалтасын ашыңыз",
    "Undo": "Болдырмау", "Redo": "Қайталау", "Fit": "Сыйғызу", "Previous": "Алдыңғы", "Next": "Келесі",
    "Classes": "Санаттар", "Boxes": "Нысандар", "Add class": "Санат қосу",
    "New class": "Жаңа санат", "Class name": "Санат атауы", "Rename": "Атын өзгерту",
    "Color": "Түс", "Remove": "Жою", "Delete box": "Жақтауды жою", "Remove class": "Санатты жою",
    "New track": "Жаңа траектория", "Set keyframe": "Тірек кадр", "Outside": "Кадрдан тыс",
    "Clear outside": "Белгіні алу", "Track {0} · {1}": "Траектория {0} · {1}",
    " · outside": " · кадрдан тыс", "key": "тірек", "interp": "аралық",
    "Scroll to pan · Ctrl + scroll to zoom · Shift + scroll horizontally":
        "Дөңгелекпен жылжыту · Ctrl — масштаб · Shift — көлденең жылжыту",
    "Click two opposite corners to draw a box": "Жақтау салу үшін қарама-қарсы екі бұрышты басыңыз",
    "Add a class, then draw a box around an object": "Санат қосып, нысанды жақтаумен қоршаңыз",
    "Autosave on": "Автосақтау қосулы", "Source frame {0}": "Бастапқы кадр {0}",
    "{0} missing files skipped": "Табылмаған файлдар саны: {0}",
    "Frame {0} of {1}": "Кадр {0} / {1}", "Shortcut: {0}": "Перне: {0}",
    "No available images. Import photos or extract video frames first.": "Алдымен сурет қосыңыз немесе бейнеден кадр алыңыз.",
    "Unreadable image or changed dimensions. Use Next to continue.": "Сурет оқылмады немесе өлшемі өзгерді. Келесі кадрға өтіңіз.",
    "Move boxes to {0}": "Жақтауларды «{0}» санатына көшіру",
    "Delete all associated boxes": "Барлық тиісті жақтауларды жою",
    "{0} has {1} boxes across the project.": "Жобада «{0}» санатына жататын {1} жақтау бар.",
    "Remove class {0}?": "«{0}» санаты жойылсын ба?",
    "Move {0} boxes to {1}.": "{0} жақтау «{1}» санатына көшіріледі.",
    "Permanently delete {0} boxes across the project.": "Жобадан {0} жақтау біржола жойылады.",
    "This clears undo history and cannot be undone.": "Өзгерістер тарихы өшеді. Бұл әрекетті қайтару мүмкін емес.",
    "Auto-annotate": "Автобелгілеу", "Next suggestion": "Келесі ұсыныс",
    "Choose a class": "Санатты таңдаңыз", "Accept": "Қабылдау", "Reject": "Қабылдамау",
    "Accept all": "Бәрін қабылдау", "Reject all": "Бәрін жою",
    "Selected suggestion": "Таңдалған ұсыныс",
    "Needs review": "Тексеру қажет", "   ·   {0} to review": "   ·   {0} тексеру қажет",
    "{0} class": "{0} санат", "{0} classes": "{0} санат",
    "{0} box": "{0} жақтау", "{0} boxes": "{0} жақтау",
    "{0} annotated": "{0} белгіленген", "{0} unannotated": "{0} белгіленбеген",
    "{0} image awaiting review is excluded.": "Тексеруді күтіп тұрған {0} сурет экспортқа кірмейді.",
    "{0} image selected": "{0} сурет таңдалды",
    "Review suggestions in Annotation before exporting.":
        "Экспорттау алдында «Белгілеу» бөліміндегі ұсыныстарды тексеріңіз.",
    "Suggestions on this frame: {0}": "Осы кадрдағы ұсыныстар: {0}",
    "Review dashed boxes. Editing a suggestion accepts it.":
        "Үзік сызықты жақтауларды тексеріңіз. Өңдеген ұсыныс қабылданады.",
    "All suggestions on this frame": "Осы кадрдағы барлық ұсыныстар",
    "{0} · {1:.0%} · review": "{0} · {1:.0%} · тексеру",
    "Only unlabeled images are scanned. Review predictions before export.":
        "Тек белгіленбеген суреттер өңделеді. Экспорт алдында ұсыныстарды тексеріңіз.",
    "Find objects": "Нысандарды табу", "Loading model...": "Модель жүктелуде…",
    "{0} of {1} images · {2} suggestions": "{0} / {1} сурет · {2} ұсыныс",
    "Prediction failed: {0}": "Болжау қатесі: {0}",
    "No new suggestions. Check the model or lower confidence.":
        "Жаңа ұсыныстар жоқ. Модельді тексеріңіз немесе сенімділік шегін төмендетіңіз.",
    "Dataset export": "Деректер жиынын экспорттау", "Boxes by class": "Санат бойынша жақтаулар",
    "Format": "Пішім", "Validation": "Тексеру", "Testing": "Сынау", "Random seed": "Бастапқы сан",
    "Skip unannotated images": "Белгіленбеген суреттерді өткізу",
    "Verify image contents and dimensions": "Суреттердің мазмұны мен өлшемін тексеру",
    "Keep frames from each video together": "Бір бейненің кадрларын бірге сақтау",
    "New output folder": "Сақтауға арналған жаңа қалта", "Choose parent folder": "Негізгі қалтаны таңдау",
    "Export dataset": "Экспорттау", "[{0}]   {1}   |   {2} boxes": "[{0}]   {1}   |   {2} жақтау",
    "{0} images   |   {1} annotated   |   {2} unannotated   |   {3} boxes   |   {4} classes":
        "{0} сурет   |   {1} белгіленген   |   {2} белгіленбеген   |   {3} жақтау   |   {4} санат",
    "{0} image files missing. Missing unlabeled files are excluded.":
        "{0} сурет табылмады. Табылмаған белгісіз суреттер есепке алынбайды.",
    "{0} images awaiting review are excluded.": "Тексеруді күтіп тұрған {0} сурет экспортқа кірмейді.",
    "{0} image": "{0} сурет", "{0} images": "{0} сурет", "{0} images selected": "{0} сурет таңдалды",
    "Choose a new output directory.": "Сақтау үшін жаңа қалтаны таңдаңыз.",
    "Add a class in Annotation first.": "Алдымен «Белгілеу» бөлімінде санат қосыңыз.",
    "Select at least 2 images for this split.": "Бұл бөлу үшін кемінде 2 сурет таңдаңыз.",
    "Select at least 3 images for this split.": "Бұл бөлу үшін кемінде 3 сурет таңдаңыз.",
    "Training and validation must both be positive. Percentages must total 100%.":
        "Оқыту және тексеру үлестері нөлден үлкен, ал қосындысы 100% болуы керек.",
    "Add independent videos or photos, or disable grouping to allow overlapping sources.":
        "Басқа бейне не сурет қосыңыз немесе кадрларды топтауды өшіріңіз.",
    "Checking and exporting images...": "Суреттер тексеріліп, экспортталуда…",
    "Exported to {0}": "Сақталған орны: {0}",
    "Export cancelled. No dataset was published.": "Экспорт тоқтатылды. Деректер жиыны сақталмады.",
    "Export failed: {0}": "Экспорт қатесі: {0}",
    "Model training": "Модельді оқыту", "Hide settings": "Баптауларды жасыру",
    "Show settings": "Баптауларды көрсету", "Expand log": "Журналды кеңейту",
    "Restore layout": "Бастапқы көрініс", "Select data.yaml": "data.yaml файлын таңдаңыз",
    "Dataset": "Деректер жиыны", "Base model": "Бастапқы модель", "Device": "Құрылғы",
    "Auto": "Автоматты", "Auto (CPU)": "Автоматты (CPU)", "Auto (GPU 0)": "Автоматты (GPU 0)",
    "Epochs": "Дәуір саны", "Batch size": "Топтама көлемі", "Image size": "Сурет өлшемі",
    "Workers": "Процесс саны", "Patience": "Күту шегі", "Box loss": "Жақтау қатесі",
    "Use a model YAML to train from scratch or enter a trusted .pt path.":
        "Басынан оқыту үшін YAML файлын немесе сенімді .pt файлының жолын көрсетіңіз.",
    "Stop after this many epochs without improvement. Zero disables early stopping.":
        "Нәтиже жақсармаса, көрсетілген дәуір санынан кейін тоқтайды. 0 — ерте тоқтатуды өшіру.",
    "Waiting for first epoch": "Алғашқы дәуірді күту", "Epoch 1": "1-дәуір",
    "Epoch %v of %m": "Дәуір %v / %m", "Training log": "Оқыту журналы",
    "Jump to latest": "Соңына өту", "Open run folder": "Нәтиже қалтасын ашу",
    "Start training": "Оқытуды бастау", "Select dataset": "Деректер жиынын таңдау",
    "Export a YOLO dataset or choose a data.yaml file.": "YOLO деректерін экспорттаңыз немесе data.yaml файлын таңдаңыз.",
    "Preparing model and dataset...": "Модель мен деректер дайындалуда…",
    "Training  /  {0}": "Оқыту  /  {0}", "Stopping training...": "Оқыту тоқтатылуда…",
    "Training stopped. Check the run folder for completed checkpoints.":
        "Оқыту тоқтатылды. Сақталған модельдерді нәтиже қалтасынан қараңыз.",
    "Best model saved to runs/{0}/weights/best.pt": "Үздік модель runs/{0}/weights/best.pt файлына сақталды",
    "Training failed. Check the training log.": "Оқыту қатесі. Оқыту журналын тексеріңіз.",
    "Stop training and close Vision Studio?": "Оқытуды тоқтатып, Vision Studio жабылсын ба?",
    "Live detection": "Нысандарды анықтау", "Expand preview": "Көріністі кеңейту",
    "Select a trusted .pt checkpoint": "Сенімді .pt файлын таңдаңыз",
    "Browse model": "Модель таңдау", "Model": "Модель", "Video file": "Бейнефайл",
    "Camera": "Камера", "RTSP stream": "RTSP ағыны", "Camera index  ": "Камера нөмірі  ",
    "Select a video file": "Бейнефайлды таңдаңыз", "Browse video": "Бейне таңдау",
    "Source": "Дереккөзі", "Confidence": "Сенімділік", "Thresholds": "Шектер", "Output": "Шығыс",
    "Publish to ROS2": "ROS2-ге жіберу", "ROS2 not found": "ROS2 табылмады",
    "ROS2 settings": "ROS2 баптаулары", "Domain ID": "Домен нөмірі", "Detections": "Нысандар",
    "JSON detections": "JSON нысандары", "Raw image": "Бастапқы сурет", "Annotated image": "Белгіленген сурет",
    "Status": "Күй", "Publish JSON detections": "Нысандарды JSON түрінде жіберу",
    "Reliable images": "Суреттерді сенімді жеткізу", "Reliable detections": "Нәтижелерді сенімді жеткізу",
    "Check output": "Нәтижені тексеру", "Start detection": "Анықтауды бастау",
    "Start detection to preview frames": "Кадрларды көру үшін анықтауды бастаңыз",
    "Train a model or browse for a checkpoint.": "Модельді оқытыңыз немесе сақталған модельді таңдаңыз.",
    "Select a source to begin.": "Бастау үшін дереккөзді таңдаңыз.",
    "Choose trusted weights": "Сенімді модельді таңдаңыз", "Choose an existing .pt model.": "Бар .pt моделін таңдаңыз.",
    "Choose an existing video file.": "Бар бейнефайлды таңдаңыз.",
    "Enter an RTSP address starting with rtsp://": "rtsp:// деп басталатын RTSP мекенжайын енгізіңіз",
    "Loading model and opening source...": "Модель жүктеліп, дереккөз ашылуда…",
    "Detecting": "Анықталуда", "Stopping detection...": "Анықтау тоқтатылуда…",
    "Detection stopped": "Анықтау тоқтатылды", "Video finished": "Бейне аяқталды",
    "Stream failed. Check the address, connection and model.": "Ағын қатесі. Мекенжайды, байланысты және модельді тексеріңіз.",
    "Detection failed: {0}": "Анықтау қатесі: {0}", "ROS2 bridge failed: {0}": "ROS2 көпірінің қатесі: {0}",
    "Frame {0}": "Кадр {0}", "Objects {0}": "Нысандар саны: {0}",
    "No detections at {0:.0%} confidence.": "{0:.0%} сенімділік шегінде нысандар табылмады.",
    "{0:.1f} FPS    /    Frame {1}    /    Objects {2}    {3}":
        "{0:.1f} FPS    /    Кадр {1}    /    Нысандар саны: {2}    {3}",
    "Video finished. No detections at {0:.0%} confidence. Check the model and validation scores.":
        "Бейне аяқталды. {0:.0%} шегінде нысандар табылмады. Модель мен тексеру нәтижелерін қараңыз.",
    "Enter a class name.": "Санат атауын енгізіңіз.", "Invalid box bounds": "Жақтау шекарасы дұрыс емес",
    "Choose a track from the same video and class.": "Осы бейне мен санатқа тиісті траекторияны таңдаңыз.",
    "This frame already has a keyframe.": "Бұл кадр тірек кадр ретінде белгіленген.",
    "Remove the keyframe before marking this frame outside.": "Алдымен тірек кадрды алып тастаңыз.",
    "This box already belongs to another track.": "Бұл жақтау басқа траекторияға тиесілі.",
    "Total is {0}%. Set the total to 100%.": "Қосындысы {0}%. Қосындыны 100%-ға жеткізіңіз.",
    "Restore missing annotated image: {0}": "Жоғалған белгіленген суретті қалпына келтіріңіз: {0}",
}

CATALOGS = {"kk": KK, "ru": RU}
