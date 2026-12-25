"""Live English and Kazakh text bindings. User data stays outside the catalog."""
from PySide6.QtWidgets import QAbstractButton, QLabel, QLineEdit, QWidget


def tr(widget, source, *values):
    text = KK.get(source, source) if widget.window().property("uiLanguage") == "kk" else source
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
        if source in KK:
            self.entries.append((widget, source, setter))

    def apply(self):
        for widget, source, setter in self.entries:
            if not hasattr(widget, "ui_message"):
                setter(tr(widget, source))


KK = {
    "Graphite": "Графит", "Light": "Ашық", "Theme": "Тақырып", "Language": "Тіл",
    "Minimize": "Жиыру", "Maximize": "Үлкейту", "Restore": "Қалпына келтіру", "Close": "Жабу",
    "Collection": "Жинақ", "Annotation": "Белгілеу", "Export": "Экспорт",
    "Training": "Оқыту", "Detection": "Анықтау",
    "New project": "Жаңа жоба", "Open project": "Жобаны ашу", "Project": "Жоба",
    "Create a new project folder": "Жаңа жоба қалтасын жасау",
    "Open project folder": "Жоба қалтасын ашу",
    "Label frames, train a model and detect objects\nin live video":
        "Кадрларды белгілеп, модельді оқытыңыз.\nБейнеден нысандарды анықтаңыз.",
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
