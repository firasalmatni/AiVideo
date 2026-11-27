import asyncio
import json
import math
import os
import subprocess
import textwrap
import time
import urllib.parse
import wave
from pathlib import Path

import arabic_reshaper
import edge_tts
import numpy as np
import requests
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ==============================================================================
# الإعدادات العامة للفيديو
# ==============================================================================
TARGET_DURATION_SEC = 600.0  # 10 دقائق بالضبط
WIDTH = 1280                 # 720p HD (مثالي وسريع لسيرفرات GitHub)
HEIGHT = 720                 # يمكنك تغييره إلى 1920x1080 إن أردت جودة أعلى
FPS = 24
VOICE_NAME = "ar-SA-HamedNeural"  # صوت عربي رجالي عميق ودرامي
VOICE_RATE = "-12%"               # إبطاء طفيف لإعطاء طابع السرد السينمائي
VOICE_PITCH = "-2Hz"

WORK_DIR = Path("build_temp")
OUTPUT_DIR = Path("output")
FINAL_VIDEO = OUTPUT_DIR / "king_story_10min.mp4"

# البحث عن خط عربي مثبت على لينكس (Ubuntu / GitHub Actions)
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/hosny/Amiri-Bold.ttf",
    "/usr/share/fonts/truetype/amiri/Amiri-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]

# ==============================================================================
# السيناريو الكامل (5 فصول - 30 مشهداً درامياً)
# ==============================================================================
STORY_SCRIPT = [
    # --- الفصل الأول ---
    {
        "type": "chapter",
        "title": "الفصل الأول: ظلال الطفولة",
        "subtitle": "حين كان البرد أقسى من أن يحتمله جسد صغير",
        "duration": 6.0,
        "mood": "dark",
    },
    {
        "type": "scene",
        "narration": "لم تبدأ قصتي في قصرٍ من رخام، ولا تحت سقفٍ تحرسه السيوف. بدأت في زقاقٍ ضيقٍ لا تصله الشمس إلا خلسة، حيث كان الجوع هو الضيف الوحيد الذي لا يتأخر عن موعده أبداً.",
        "prompt": "cinematic dark moody medieval narrow alley at dawn, poor young boy in ragged clothes looking at distant castle on a misty mountain, volumetric fog, realistic, 8k",
        "mood": "dark",
    },
    {
        "type": "scene",
        "narration": "كنت صغيراً جداً حين أدركت أن العالم لا يرحم الضعفاء. كانت يداي الصغيرتان تعرفان خشونة الحجارة وبرد الشتاء قبل أن تعرفا دفء الألعاب أو طعم الطمأنينة.",
        "prompt": "close up of poor child small dusty hands holding a piece of dry bread near a dim fireplace, cold winter night, melancholic cinematic lighting, photorealistic",
        "mood": "dark",
    },
    {
        "type": "scene",
        "narration": "في كل صباح، كنت أخرج حافي القدمين أجمع الحطب وأحمل ما يعجز عنه الكبار، فقط لأعود بكسرة خبزٍ تسكت أنين الليل الطويل في بيتنا المتهالك.",
        "prompt": "poor young boy carrying heavy firewood on a snowy rocky path in medieval village, overcast grey sky, cinematic film grain, dramatic lighting",
        "mood": "dark",
    },
    {
        "type": "scene",
        "narration": "كان أطفال الحي يضحكون من ثيابي الممزقة، وكان التجار يطردونني من أمام أبوابهم كأن الفقر جريمةٌ ارتكبتها بيدي، ولم يكن أمامي سوى الصمت والانكسار.",
        "prompt": "medieval bustling market square, lonely poor child standing outside a warm lit bakery in the rain, cold blue color grading, emotional cinema shot",
        "mood": "dark",
    },
    {
        "type": "scene",
        "narration": "لكن في أعماق ذلك الصمت، كان هناك شيءٌ ما يتكوّن ببطء. لم أكن أعرف اسمه آنذاك، لكنه كان يشبه جمرةً صغيرةً مدفونةً تحت جبلٍ من الرماد.",
        "prompt": "glowing single ember in dark ashes, macro cinematic shot, warm orange light fighting deep darkness, symbolic atmosphere",
        "mood": "dark",
    },
    {
        "type": "scene",
        "narration": "كل ليلةٍ كنت أنظر من شق السقف إلى النجوم البعيدة، وأهمس لنفسي: هل سأعيش هكذا إلى الأبد؟ أم أن لهذا الليل فجراً لا يراه سواي؟",
        "prompt": "young boy lying on straw bed looking up through broken wooden roof at starry night sky, moonlight beam, cinematic storytelling, moody",
        "mood": "dark",
    },

    # --- الفصل الثاني ---
    {
        "type": "chapter",
        "title": "الفصل الثاني: سنوات الانكسار والصبر",
        "subtitle": "المعاناة إما أن تسحقك... أو تصقل منك سيفاً",
        "duration": 6.0,
        "mood": "dark",
    },
    {
        "type": "scene",
        "narration": "مرت السنوات ثقيلةً كالسلاسل. كبرتُ قبل أواني، وصارت تجاعيد التعب تسكن عينيّ وأنا ما زلت في مقتبل العمر، أعمل في الإسطبلات والحدادة من الفجر حتى منتصف الليل.",
        "prompt": "teenage boy working in a medieval blacksmith forge, sparks flying, sweat and soot on face, intense orange firelight, dramatic cinematic shot",
        "mood": "dark",
    },
    {
        "type": "scene",
        "narration": "ذات شتاءٍ قاسٍ، فقدتُ آخر ما تبقى لي من سندٍ في هذه الدنيا. وقفتُ وحيداً تحت المطر الغزير، أشعر بأن الأرض كلها تنسحب من تحت قدميّ بلا رحمة.",
        "prompt": "lone young man standing in pouring rain on a muddy hill at twilight, dark storm clouds, extreme cinematic loneliness, blue teal grading",
        "mood": "dark",
    },
    {
        "type": "scene",
        "narration": "سقطتُ على ركبتيّ مراراً، وتذوقتُ مرارة الظلم من أصحاب النفوذ الذين كانوا يرون البشر مجرد أرقامٍ تُداس ليرتفع فوقها مجدهم الزائف.",
        "prompt": "tired young man kneeling in mud as armored royal horsemen ride past in mist, dramatic low angle cinematic shot, dark medieval atmosphere",
        "mood": "dark",
    },
    {
        "type": "scene",
        "narration": "في تلك اللحظة، كان بإمكاني أن أستسلم لليأس كما فعل كثيرون غيري. كان الاستسلام سهلاً ومريحاً، لكن صوتاً داخلياً رفض أن ينحني.",
        "prompt": "determined young man standing up slowly in rain, fierce eyes reflecting lightning flash, dramatic chiaroscuro lighting, photorealistic",
        "mood": "dark",
    },
    {
        "type": "scene",
        "narration": "بدأتُ أتعلم كل شيءٍ في الخفاء. كنت أقرأ بقايا المخطوطات الممزقة على ضوء شمعةٍ ذائبة، وأراقب الحكماء والقادة لأفهم كيف تُدار الممالك وكيف تسقط العروش.",
        "prompt": "young man secretly reading ancient scrolls by a single melting candle in a dark cellar, dust particles in light, cinematic realistic",
        "mood": "transition",
    },
    {
        "type": "scene",
        "narration": "المعاناة التي ظننتُ يوماً أنها لعنة، تحولت إلى أعظم مدرسة. علّمتني كيف أقرأ وجوه الناس، وكيف أصمد حين يهتز الجميع، وكيف أرى الفرص وسط العاصفة.",
        "prompt": "young man standing on cliff edge overlooking a stormy sea at sunrise, wind blowing cloak, epic cinematic wide shot, dark to warm tones",
        "mood": "transition",
    },

    # --- الفصل الثالث ---
    {
        "type": "chapter",
        "title": "الفصل الثالث: الشرارة التي غيّرت القدر",
        "subtitle": "لحظةٌ واحدة قد تختصر عمراً كاملاً من الانتظار",
        "duration": 6.0,
        "mood": "transition",
    },
    {
        "type": "scene",
        "narration": "كانت المملكة آنذاك تغرق في الفوضى. جفافٌ يلتهم المحاصيل، وفسادٌ ينهش القصر، وملكٌ هرمٌ لا يرى ما يجري خلف أسواره العالية، بينما العدو يتربص على الحدود.",
        "prompt": "ancient grand medieval kingdom in turmoil, smoky horizon, dry fields outside towering castle walls, ominous clouds, epic cinematic shot",
        "mood": "transition",
    },
    {
        "type": "scene",
        "narration": "في ليلةٍ لم تكن تشبه أي ليلةٍ أخرى، اندلع حريقٌ هائلٌ في مستودعات الغلال الملكية، وهرب الحراس والوزراء خوفاً على حياتهم، تاركين المدينة لمصيرها المظلم.",
        "prompt": "massive fire engulfing medieval stone granary at night, chaotic embers flying in the sky, dramatic cinematic action scene, intense orange glow",
        "mood": "transition",
    },
    {
        "type": "scene",
        "narration": "لم أفكر مرتين. اندفعتُ وسط الدخان والنار، وقدتُ البسطاء والفقراء لفتح قنوات المياه وإنقاذ قوت المدينة، لأنني أعرف أكثر من أي شخصٍ آخر ماذا يعني أن ينام طفلٌ جائعاً.",
        "prompt": "brave young man leading villagers through smoke and fire to save grain supplies, heroic silhouette, cinematic embers and dramatic light",
        "mood": "transition",
    },
    {
        "type": "scene",
        "narration": "مع شروق الشمس، كانت النيران قد خمدت، لكن اسماً جديداً قد اشتعل على ألسنة الناس. لم أعد ذلك الفتى المنسي في الأزقة؛ لقد رأى الناس في عينيّ ما فقدوه في حكامهم.",
        "prompt": "golden sunrise over smoky medieval city, crowd of grateful citizens looking at a soot-covered young hero, inspiring cinematic framing",
        "mood": "transition",
    },
    {
        "type": "scene",
        "narration": "وصل الخبر إلى القصر كالصاعقة. استُدعيتُ للمرة الأولى في حياتي لأعبر تلك البوابات الذهبية التي كنتُ أنظر إليها من بعيد وأنا طفلٌ يرتجف من البرد.",
        "prompt": "humble young man walking toward massive ornate golden palace gates opening in sunlight, royal guards standing aside, epic wide cinematic shot",
        "mood": "transition",
    },
    {
        "type": "scene",
        "narration": "حين دخلتُ قاعة العرش، لم أشعر بالرهبة كما توقعوا. كنتُ أعرف حجم الألم خارج تلك الجدران، وكان الصدق هو السلاح الوحيد الذي أحمله.",
        "prompt": "young man standing confidently in center of grand medieval throne hall, shafts of light streaming through stained glass windows, cinematic epic",
        "mood": "transition",
    },

    # --- الفصل الرابع ---
    {
        "type": "chapter",
        "title": "الفصل الرابع: المفاجأة الكبرى",
        "subtitle": "حين ينقلب القدر في لحظةٍ لا يتوقعها أحد",
        "duration": 6.0,
        "mood": "royal",
    },
    {
        "type": "scene",
        "narration": "في الأسابيع التالية، انكشفت مؤامرةٌ كبرى كان يدبرها كبار القادة للاستيلاء على الحكم. وبذكاءٍ صقلته سنوات الشقاء، استطعتُ كشف الخيانة وحماية المملكة من السقوط في اللحظة الأخيرة.",
        "prompt": "dramatic candlelit war room with maps and secret sealed letters, mysterious shadows, tense medieval political intrigue, cinematic 8k",
        "mood": "royal",
    },
    {
        "type": "scene",
        "narration": "رحل الملك القديم فجأةً دون وريثٍ يحظى بثقة الشعب، ووقف الجميع على حافة حربٍ أهليةٍ تأكل الأخضر واليابس. عمّ الصمت الثقيل أرجاء القصر والساحات.",
        "prompt": "empty golden medieval throne illuminated by a single beam of light, silent grand hall, crown resting on a red velvet cushion, epic atmosphere",
        "mood": "royal",
    },
    {
        "type": "scene",
        "narration": "وفي لحظةٍ حبست أنفاس التاريخ، اجتمع مجلس الحكماء وارتفعت هتافات الآلاف خارج الأسوار باسمٍ واحدٍ فقط. لم أصدق أذنيّ حين التفتت كل العيون نحوي.",
        "prompt": "massive crowd of medieval citizens cheering in grand plaza in front of royal palace under golden sunset sky, epic wide cinematic shot",
        "mood": "royal",
    },
    {
        "type": "scene",
        "narration": "فجأة... وجدتُ نفسي أرتدي عباءة الملوك. الفتى الذي كان ينام على التراب ويحلم بكسرة خبز، صار بين ليلةٍ وضحاها حارساً لمصير أمةٍ كاملة.",
        "prompt": "royal velvet cloak being placed on shoulders of a young man in a majestic hall, golden light rays, emotional awe, cinematic photorealistic",
        "mood": "royal",
    },
    {
        "type": "scene",
        "narration": "حين وُضع التاج الذهبي على رأسي، لم أشعر بالغرور ولا بالانتصار على من ظلموني. شعرتُ بثقل الأمانة، وتذكرتُ على الفور وجه ذلك الطفل الجائع الذي كنته يوماً.",
        "prompt": "close up of an ornate medieval golden crown being placed on young king head, shallow depth of field, warm golden cinematic lighting, majestic",
        "mood": "royal",
    },
    {
        "type": "scene",
        "narration": "نظرتُ إلى يديّ اللتين حملتا الحطب والحديد في صغري، وها هما اليوم تحملان صولجان العدل. كان التحول مذهلاً لدرجة أنني خشيتُ للحظة أن أستيقظ فأجد نفسي في ذلك الزقاق القديم.",
        "prompt": "young king standing on high palace balcony overlooking vast illuminated kingdom at golden hour, wind blowing royal cape, breathtaking epic view",
        "mood": "royal",
    },

    # --- الفصل الخامس ---
    {
        "type": "chapter",
        "title": "الفصل الخامس: عهدٌ جديد من العدل",
        "subtitle": "من ذاق الألم... لا يمكن أن يصبح طاغية",
        "duration": 6.0,
        "mood": "royal",
    },
    {
        "type": "scene",
        "narration": "في أول يومٍ لي على العرش، لم أُقم ولائم للأثرياء، بل أمرتُ بفتح مخازن القصر لكل فقيرٍ ومحتاج، وأسستُ مدارس للأطفال الذين يشبهونني في صغري.",
        "prompt": "benevolent young king walking among happy villagers in a sunny prosperous medieval town, golden warm lighting, hopeful cinematic atmosphere",
        "mood": "royal",
    },
    {
        "type": "scene",
        "narration": "أبقيتُ حذائي القديم الممزق في غرفةٍ سريةٍ خلف العرش، أزوره كلما أوشكتُ أن أنسى من أين جئت، ليذكرني دائماً أن العظمة الحقيقية ليست في التاج، بل في الرحمة.",
        "prompt": "pair of old worn muddy shoes resting respectfully beside a gleaming golden crown on a wooden table, warm sunlight beam, symbolic cinematic shot",
        "mood": "royal",
    },
    {
        "type": "scene",
        "narration": "تحولت المملكة في سنواتٍ قليلةٍ من أرضٍ يائسةٍ إلى منارةٍ للعدل والازدهار. ولم يعد هناك طفلٌ واحدٌ ينام وهو ينظر من شق السقف متسائلاً إن كان الغد سيحمل له أملاً.",
        "prompt": "prosperous gleaming medieval city surrounded by green valleys under bright golden sky, birds flying, majestic cinematic aerial view",
        "mood": "royal",
    },
    {
        "type": "scene",
        "narration": "تلك كانت رحلتي... من قاع المعاناة والبرد، إلى قمة المجد والمسؤولية. وإن كانت حياتي قد علمتني درساً واحداً، فهو أن أشد الليالي ظلمةً هي التي تسبق أعظم شروق.",
        "prompt": "majestic young king standing silhouetted against a breathtaking sunrise over mountains and castle, epic golden rays, inspirational ending shot",
        "mood": "royal",
    },
    {
        "type": "scene",
        "narration": "لا تيأس أبداً مهما اشتدت عليك العواصف؛ فقد يكون القدر يختبر صبرك الآن، فقط ليجهزك للعرش الذي ينتظرك في اللحظة التي لا تتوقعها.",
        "prompt": "epic golden crown resting on stone parapet overlooking sunlit horizon clouds, majestic cinematic finale, warm inspiring glow, 8k",
        "mood": "royal",
    },
    # --- الخاتمة ---
    {
        "type": "chapter",
        "title": "النهاية",
        "subtitle": "من رحم المعاناة... يُولد الملوك",
        "duration": 8.0,
        "mood": "royal",
    },
]


# ==============================================================================
# أدوات مساعدة: الخطوط، النصوص العربية، وفحص المدة
# ==============================================================================
def get_font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def shape_arabic_line(text: str) -> str:
    reshaped = arabic_reshaper.reshape(text)
    return get_display(reshaped)


def wrap_arabic_text(text: str, max_chars: int = 48) -> list[str]:
    lines = textwrap.wrap(text, width=max_chars)
    return [shape_arabic_line(line) for line in lines]


def run_cmd(cmd: list[str]) -> None:
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg command failed:\n{' '.join(cmd)}\nSTDERR:\n{result.stderr}")


def get_audio_duration(audio_path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


# ==============================================================================
# 1. توليد التعليق الصوتي عبر Edge-TTS
# ==============================================================================
async def generate_tts(text: str, out_path: Path, retries: int = 4) -> None:
    for attempt in range(1, retries + 1):
        try:
            communicate = edge_tts.Communicate(
                text=text,
                voice=VOICE_NAME,
                rate=VOICE_RATE,
                pitch=VOICE_PITCH,
            )
            await communicate.save(str(out_path))
            if out_path.exists() and out_path.stat().st_size > 1000:
                return
        except Exception as exc:
            print(f"[TTS Warning] Attempt {attempt} failed: {exc}")
            await asyncio.sleep(2 * attempt)
    raise RuntimeError(f"Failed to generate TTS for: {text[:40]}...")


# ==============================================================================
# 2. جلب أو توليد الصور السينمائية (مع بديل تلقائي مضمون)
# ==============================================================================
def create_fallback_background(out_path: Path, mood: str, seed: int) -> None:
    """يولّد خلفية سينمائية فنية متدرجة في حال فشل الاتصال بخادم الصور."""
    rng = np.random.default_rng(seed)
    palettes = {
        "dark": ((12, 18, 30), (40, 52, 72), (180, 140, 90)),
        "transition": ((22, 18, 35), (85, 45, 38), (235, 160, 75)),
        "royal": ((28, 16, 12), (110, 72, 24), (255, 215, 110)),
    }
    top_col, bot_col, glow_col = palettes.get(mood, palettes["dark"])

    y = np.linspace(0, 1, HEIGHT)[:, None]
    x = np.linspace(0, 1, WIDTH)[None, :]
    img_arr = np.zeros((HEIGHT, WIDTH, 3), dtype=np.float32)

    for c in range(3):
        img_arr[:, :, c] = top_col[c] * (1 - y) + bot_col[c] * y

    # إضافة توهج سينمائي في المنتصف/الأفق
    cx = rng.uniform(0.35, 0.65)
    cy = rng.uniform(0.30, 0.60)
    dist = np.sqrt((x - cx) ** 2 + (y - cy) ** 2)
    glow = np.exp(-dist * 3.2) * 0.55
    for c in range(3):
        img_arr[:, :, c] = np.clip(img_arr[:, :, c] + glow * glow_col[c], 0, 255)

    # إضافة ذرات ضوء/نجوم خفيفة
    img = Image.fromarray(img_arr.astype(np.uint8))
    draw = ImageDraw.Draw(img)
    for _ in range(120):
        px = int(rng.integers(0, WIDTH))
        py = int(rng.integers(0, HEIGHT))
        r = int(rng.integers(1, 3))
        alpha_val = int(rng.integers(150, 255))
        draw.ellipse((px - r, py - r, px + r, py + r), fill=(alpha_val, alpha_val, min(255, alpha_val)))

    img = img.filter(ImageFilter.GaussianBlur(radius=0.8))
    img.save(out_path, "PNG")


def fetch_scene_image(prompt: str, out_path: Path, mood: str, seed: int) -> None:
    if out_path.exists():
        return

    # الخيار 1: استخدام Hugging Face API إذا وفّرت مفتاح HF_TOKEN في أسرار GitHub
    hf_token = os.getenv("HF_TOKEN", "").strip()
    if hf_token:
        try:
            api_url = "https://api-inference.huggingface.co/models/black-forest-labs/FLUX.1-schnell"
            headers = {"Authorization": f"Bearer {hf_token}"}
            resp = requests.post(api_url, headers=headers, json={"inputs": prompt}, timeout=60)
            if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("image"):
                out_path.write_bytes(resp.content)
                return
        except Exception as exc:
            print(f"[HF Warning] {exc}")

    # الخيار 2: استخدام Pollinations المجاني بدون مفتاح
    encoded = urllib.parse.quote(prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded}?width={WIDTH}&height={HEIGHT}&seed={seed}&nologo=true&model=flux"
    for attempt in range(1, 3):
        try:
            resp = requests.get(url, timeout=45)
            if resp.status_code == 200 and len(resp.content) > 15000:
                out_path.write_bytes(resp.content)
                # التحقق من صلاحية الصورة
                with Image.open(out_path) as im:
                    im.convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS).save(out_path, "PNG")
                return
        except Exception as exc:
            print(f"[Image API Warning] Scene {seed} attempt {attempt}: {exc}")
            time.sleep(3)

    # الخيار 3: بديل برمجي مضمون 100%
    print(f"[Fallback] Generating procedural cinematic scene {seed}")
    create_fallback_background(out_path, mood, seed)


# ==============================================================================
# 3. رسم طبقات الترجمة العربية وبطاقات الفصول (بدون تقطع حروف)
# ==============================================================================
def create_subtitle_overlay(text: str, out_path: Path) -> None:
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # أشرطة سينمائية خفيفة في الأعلى والأسفل
    bar_h = int(HEIGHT * 0.07)
    draw.rectangle([(0, 0), (WIDTH, bar_h)], fill=(0, 0, 0, 210))
    draw.rectangle([(0, HEIGHT - bar_h), (WIDTH, HEIGHT)], fill=(0, 0, 0, 210))

    font = get_font(34)
    lines = wrap_arabic_text(text, max_chars=52)
    line_heights = []
    line_widths = []

    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        line_widths.append(bbox[2] - bbox[0])
        line_heights.append(bbox[3] - bbox[1])

    spacing = 14
    total_text_h = sum(line_heights) + spacing * max(0, len(lines) - 1)
    box_pad_x, box_pad_y = 36, 20
    box_w = min(WIDTH - 100, max(line_widths) + box_pad_x * 2)
    box_h = total_text_h + box_pad_y * 2

    box_x0 = (WIDTH - box_w) // 2
    box_y1 = HEIGHT - bar_h - 18
    box_y0 = box_y1 - box_h

    # خلفية شبه شفافة أنيقة خلف الترجمة
    draw.rounded_rectangle(
        [(box_x0, box_y0), (box_x0 + box_w, box_y1)],
        radius=16,
        fill=(10, 10, 15, 175),
        outline=(212, 175, 55, 120),
        width=2,
    )

    curr_y = box_y0 + box_pad_y
    for idx, line in enumerate(lines):
        w = line_widths[idx]
        x = (WIDTH - w) // 2
        # ظل خفيف للنص لزيادة الوضوح
        draw.text((x + 2, curr_y + 2), line, font=font, fill=(0, 0, 0, 230))
        draw.text((x, curr_y), line, font=font, fill=(255, 250, 235, 255))
        curr_y += line_heights[idx] + spacing

    overlay.save(out_path, "PNG")


def create_chapter_card(title: str, subtitle: str, mood: str, out_path: Path, seed: int) -> None:
    bg_tmp = out_path.with_suffix(".bg.png")
    create_fallback_background(bg_tmp, mood, seed)
    img = Image.open(bg_tmp).convert("RGBA")

    # تعتيم سينمائي
    dark_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 130))
    img = Image.alpha_composite(img, dark_layer)
    draw = ImageDraw.Draw(img)

    title_font = get_font(58)
    sub_font = get_font(32)

    shaped_title = shape_arabic_line(title)
    shaped_sub = shape_arabic_line(subtitle)

    tb = draw.textbbox((0, 0), shaped_title, font=title_font)
    sb = draw.textbbox((0, 0), shaped_sub, font=sub_font)

    tx = (WIDTH - (tb[2] - tb[0])) // 2
    ty = HEIGHT // 2 - 75
    sx = (WIDTH - (sb[2] - sb[0])) // 2
    sy = HEIGHT // 2 + 25

    # خط ذهبي زخرفي في المنتصف
    draw.line([(WIDTH // 2 - 180, HEIGHT // 2 + 5), (WIDTH // 2 + 180, HEIGHT // 2 + 5)], fill=(212, 175, 55, 220), width=3)

    draw.text((tx + 3, ty + 3), shaped_title, font=title_font, fill=(0, 0, 0, 220))
    draw.text((tx, ty), shaped_title, font=title_font, fill=(245, 210, 115, 255))

    draw.text((sx + 2, sy + 2), shaped_sub, font=sub_font, fill=(0, 0, 0, 200))
    draw.text((sx, sy), shaped_sub, font=sub_font, fill=(235, 235, 235, 240))

    img.convert("RGB").save(out_path, "PNG")
    bg_tmp.unlink(missing_ok=True)


# ==============================================================================
# 4. توليد موسيقى تصويرية سينمائية متدرجة (تتحول من الحزن إلى المجد)
# ==============================================================================
def generate_cinematic_bgm(duration_sec: float, out_wav: Path) -> None:
    """يولّد خلفية موسيقية هادئة (Ambient Pad) تتطور درامياً مع القصة."""
    sample_rate = 22050
    chunk_sec = 10
    total_samples = int(duration_sec * sample_rate)

    # النصف الأول: D Minor حزين (D2, A2, F3, A3) | النصف الثاني: D Major مهيب (D2, A2, F#3, D4)
    minor_freqs = [73.42, 110.0, 174.61, 220.0]
    major_freqs = [73.42, 110.0, 185.00, 293.66]

    with wave.open(str(out_wav), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)

        written = 0
        while written < total_samples:
            n = min(sample_rate * chunk_sec, total_samples - written)
            t = (np.arange(n, dtype=np.float32) + written) / sample_rate
            progress = t / duration_sec  # من 0.0 إلى 1.0

            # انتقال ناعم بين الحزن والفخر حول منتصف الفيديو
            blend = np.clip((progress - 0.45) / 0.15, 0.0, 1.0)
            lfo = 0.75 + 0.25 * np.sin(2 * np.pi * 0.12 * t)

            minor_sig = sum(np.sin(2 * np.pi * f * t) * (0.4 / (i + 1)) for i, f in enumerate(minor_freqs))
            major_sig = sum(np.sin(2 * np.pi * f * t) * (0.4 / (i + 1)) for i, f in enumerate(major_freqs))

            signal = ((1.0 - blend) * minor_sig + blend * major_sig) * lfo

            # Fade in في البداية و Fade out في النهاية
            fade_in = np.clip(t / 4.0, 0.0, 1.0)
            fade_out = np.clip((duration_sec - t) / 5.0, 0.0, 1.0)
            signal = signal * fade_in * fade_out * 0.22

            pcm = np.clip(signal * 32767, -32767, 32767).astype(np.int16)
            wf.writeframes(pcm.tobytes())
            written += n


# ==============================================================================
# 5. رندرة كل مشهد عبر FFmpeg مع حركة الكاميرا (Ken Burns)
# ==============================================================================
def render_chapter_clip(card_img: Path, duration: float, out_mp4: Path) -> None:
    fade_out_start = max(0.1, duration - 0.8)
    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-t", f"{duration:.3f}", "-i", str(card_img),
        "-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=r=44100:cl=stereo",
        "-vf", f"scale={WIDTH}:{HEIGHT},fade=t=in:st=0:d=0.8,fade=t=out:st={fade_out_start:.3f}:d=0.8,format=yuv420p",
        "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-shortest",
        str(out_mp4),
    ]
    run_cmd(cmd)


def render_scene_clip(
    bg_img: Path,
    sub_img: Path,
    voice_mp3: Path,
    duration: float,
    zoom_in: bool,
    out_mp4: Path,
) -> None:
    total_frames = int(math.ceil(duration * FPS))
    fade_out_start = max(0.1, duration - 0.7)

    # حركة كاميرا ناعمة متناوبة (تقريب أو تبعيد) لتجنب الملل البصري
    if zoom_in:
        zoom_expr = f"min(1.0+0.14*on/{total_frames},1.14)"
    else:
        zoom_expr = f"max(1.14-0.14*on/{total_frames},1.0)"

    filter_complex = (
        f"[0:v]scale={WIDTH*2}:{HEIGHT*2}:force_original_aspect_ratio=increase,"
        f"crop={WIDTH*2}:{HEIGHT*2},"
        f"zoompan=z='{zoom_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s={WIDTH}x{HEIGHT}:fps={FPS},"
        f"format=rgba[bg];"
        f"[bg][1:v]overlay=0:0,fade=t=in:st=0:d=0.7,fade=t=out:st={fade_out_start:.3f}:d=0.7,format=yuv420p[v];"
        f"[2:a]aformat=sample_rates=44100:channel_layouts=stereo,adelay=600|600,apad,atrim=0:{duration:.3f}[a]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-framerate", "1", "-i", str(bg_img),
        "-i", str(sub_img),
        "-i", str(voice_mp3),
        "-filter_complex", filter_complex,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-t", f"{duration:.3f}",
        str(out_mp4),
    ]
    run_cmd(cmd)


# ==============================================================================
# المحرك الرئيسي: تنسيق التوقيت الدقيق (600 ثانية) والدمج النهائي
# ==============================================================================
async def build_full_video() -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("=== [1/5] توليد التعليق الصوتي لجميع المشاهد ===")
    scene_audio_durations: dict[int, float] = {}
    fixed_cards_duration = 0.0
    scene_indices = []

    for idx, item in enumerate(STORY_SCRIPT):
        if item["type"] == "chapter":
            fixed_cards_duration += item["duration"]
        else:
            scene_indices.append(idx)
            audio_path = WORK_DIR / f"voice_{idx:03d}.mp3"
            if not audio_path.exists():
                await generate_tts(item["narration"], audio_path)
            dur = get_audio_duration(audio_path)
            scene_audio_durations[idx] = dur
            print(f"  المشهد {idx:02d}: مدة الصوت = {dur:.2f} ثانية")

    total_speech = sum(scene_audio_durations.values())
    # حساب الفجوة الزمنية وتوزيعها بدقة كوقفات سينمائية للوصول إلى 600 ثانية بالضبط
    remaining_sec = TARGET_DURATION_SEC - (total_speech + fixed_cards_duration)
    extra_per_scene = max(1.8, remaining_sec / len(scene_indices))

    scene_target_durations: dict[int, float] = {}
    for idx in scene_indices:
        scene_target_durations[idx] = scene_audio_durations[idx] + extra_per_scene

    planned_total = fixed_cards_duration + sum(scene_target_durations.values())
    print(f"\n=== ملخص التوقيت الدقيق ===")
    print(f"  مجموع التعليق الصوتي : {total_speech:.2f} ثانية")
    print(f"  فواصل الفصول         : {fixed_cards_duration:.2f} ثانية")
    print(f"  الوقفة لكل مشهد      : {extra_per_scene:.2f} ثانية")
    print(f"  المدة النهائية المخططة: {planned_total:.2f} ثانية ({planned_total/60:.2f} دقيقة)\n")

    print("=== [2/5] تجهيز الصور السينمائية والترجمة العربية ===")
    clip_paths: list[Path] = []

    for idx, item in enumerate(STORY_SCRIPT):
        clip_path = WORK_DIR / f"clip_{idx:03d}.mp4"
        clip_paths.append(clip_path)

        if item["type"] == "chapter":
            card_path = WORK_DIR / f"card_{idx:03d}.png"
            create_chapter_card(item["title"], item["subtitle"], item["mood"], card_path, seed=1000 + idx)
            print(f"  رندرة بطاقة الفصل {idx:02d}...")
            render_chapter_clip(card_path, item["duration"], clip_path)
        else:
            bg_path = WORK_DIR / f"bg_{idx:03d}.png"
            sub_path = WORK_DIR / f"sub_{idx:03d}.png"
            voice_path = WORK_DIR / f"voice_{idx:03d}.mp3"

            fetch_scene_image(item["prompt"], bg_path, item["mood"], seed=2000 + idx)
            create_subtitle_overlay(item["narration"], sub_path)

            print(f"  رندرة المشهد {idx:02d} ({scene_target_durations[idx]:.2f} ثانية)...")
            render_scene_clip(
                bg_img=bg_path,
                sub_img=sub_path,
                voice_mp3=voice_path,
                duration=scene_target_durations[idx],
                zoom_in=(idx % 2 == 0),
                out_mp4=clip_path,
            )

    print("\n=== [3/5] دمج جميع المقاطع بدون فقدان جودة ===")
    concat_file = WORK_DIR / "concat_list.txt"
    with concat_file.open("w", encoding="utf-8") as f:
        for cp in clip_paths:
            f.write(f"file '{cp.resolve().as_posix()}'\n")

    merged_no_bgm = WORK_DIR / "merged_raw.mp4"
    run_cmd([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-c", "copy",
        str(merged_no_bgm),
    ])

    actual_dur = get_audio_duration(merged_no_bgm)
    print(f"  المدة الفعلية بعد الدمج: {actual_dur:.2f} ثانية")

    print("\n=== [4/5] توليد الموسيقى التصويرية ومزجها مع الصوت ===")
    custom_bgm = Path("bgm.mp3")
    if custom_bgm.exists():
        bgm_source = custom_bgm
        print("  تم العثور على ملف bgm.mp3 مخصص وسيتم استخدامه.")
    else:
        bgm_source = WORK_DIR / "cinematic_bgm.wav"
        generate_cinematic_bgm(actual_dur, bgm_source)

    print("\n=== [5/5] تصدير الفيديو النهائي ===")
    run_cmd([
        "ffmpeg", "-y",
        "-i", str(merged_no_bgm),
        "-stream_loop", "-1", "-i", str(bgm_source),
        "-filter_complex",
        "[0:a]volume=1.0[voice];[1:a]volume=0.22[music];[voice][music]amix=inputs=2:duration=first:dropout_transition=3[aout]",
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(FINAL_VIDEO),
    ])

    final_dur = get_audio_duration(FINAL_VIDEO)
    size_mb = FINAL_VIDEO.stat().st_size / (1024 * 1024)
    print(f"\nتم بنجاح! الفيديو جاهز في: {FINAL_VIDEO}")
    print(f"المدة النهائية: {final_dur:.2f} ثانية ({final_dur/60:.2f} دقيقة) | الحجم: {size_mb:.1f} MB")


if __name__ == "__main__":
    asyncio.run(build_full_video())
