from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SOURCE_ROOT = Path(__file__).resolve().parents[2]


class AppSettings(BaseSettings):
    # extra='ignore'：.env 里已退役的键（operator_* / langsmith / openai / psychology_* …，
    # 2026-10-08 删除）照旧无害。
    model_config = SettingsConfigDict(
        env_file='.env',
        env_file_encoding='utf-8',
        env_prefix='NUTMEG_',
        extra='ignore',
    )

    data_dir: Path = Path('.nutmeg-data')
    production_data_dir: Path = Field(
        default_factory=lambda: (_SOURCE_ROOT / '.nutmeg-data').resolve()
    )
    # 定时 claude -p 的模型分档（2026-09-23 Jun 裁定）：
    #   逻辑层只把卡片字段说成人话、cites 逐条校验兜底 → 便宜模型；
    #   深研产出 stance/tilt/falsifier，是判断层 → 空串＝不传 --model，
    #   继承 Claude Code 默认（opus）。
    # 实际用的模型名会写进 brief 卡片 logic.model 与 research-*.json 的 model，供记分牌按模型分层。
    #   实测 2026-09-23：haiku 64–70s/场且往正文里漏字段名，sonnet 31s/场、说人话 → 默认 sonnet。
    model_logic: str = 'sonnet'
    # 模型分工（2026-12-03 Jun：能发挥判断力的环节尽量用 Fable；事实核验换最新 Opus）。
    #   判断档＝追问、解读句、应答员；空串＝沿用逻辑层。撞到额度用尽改用回退模型再跑一次。
    #   核验档＝事实核验；与深研用不同的模型，避免自己核自己。空串＝沿用逻辑层。
    #   入库转录、分诊仍走逻辑层；读者 B 仍走 model_reader。
    model_judgment: str = ''
    model_judgment_fallback: str = ''
    model_factcheck: str = ''
    model_research: str = ''
    # 深研的回退模型与思考强度（2026-12-03 Jun：能用 Fable 就用 Fable，额度不够换最新 Opus）。
    #   `model_research` 撞到额度用尽时改用 `model_research_fallback` 重跑这一场，之后 30 分钟
    #   直接走回退；空串＝不回退（旧行为：整轮停）。`research_effort` 空串＝不传 --effort。
    model_research_fallback: str = ''
    research_effort: str = ''
    # 系统一读者（2026-10-02 判断 rubric）：只读研究文本、只回类型化问题的概率、不解释——
    # Jev 形状的任务，便宜模型即可；两读 kappa 与历史重打分都走它。
    model_reader: str = 'haiku'
    # 深研第二段「补充考虑」（2026-11-23 试行）：系统一点到的场再答几条封闭追问，每场一次
    # 无联网调用（逻辑层模型）。默认关闭，开启由 Jun 本人改 .env；`research types` 零模型不受此限。
    research_supplement: bool = False
    # 展现层回译（第 ③ 块，2026-11-25）：英文研究里给人看的自由文字译成中文存旁车，每份研究一次
    # 无联网调用（读者档模型）。默认关闭，开启由 Jun 本人改 .env；`research translate --dry-run`
    # 零模型不受此限。研究是中文时本块什么都不做。
    present_translate: bool = False
    # 系统一盲看第一印象（F30，2026-12-22 Jun「可以，做」）：每份深研写完、开球之前，删价后交
    # Haiku（claude-haiku-5-5）答热门胜不胜，写侧车 `fi-*`。每场一次无联网调用；跟在每次
    # `research run` / `research refresh` 的刷新末尾（`_refresh`），已有的不重问。只展示、不进判断。
    # 默认开（Jun 当次批了）；关掉＝不再新写，已写的照常展示。测试一律钉成关。
    first_impression: bool = True
    # 深研用哪种语言写（2026-11-25 第 ② 块）：zh｜en，决定现役研究的语言。只由 Jun 本人改 .env。
    # 英文试跑（`research run --lang en --trial`）不看这个开关，产物也不进现役目录。
    research_lang: str = 'zh'
    # 类 Super-agent S5（2026-11-17 计划）：一律默认关闭，开启由 Jun 本人改 .env 并当次重启路由。
    # 分析包起草员：off｜shadow（只起草、停售前对谁都不可见、只记事件）｜live（卡片显示草稿）。
    # off 时任何入口（路由、CLI、--manual、Python 直调）都不真调模型。
    agent_packet_drafter: str = 'off'
    # 起草模型：空＝继承默认（与会话出包同级）；改档由 Jun 签
    model_packet: str = ''
    packet_draft_effort: str = ''
    packet_draft_row_usd: float = 0.60
    packet_draft_compose_usd: float = 1.50
    packet_draft_max_runs: int = 2
    # 预筛批量提名（S5.3）：Jun 签族口径提案后才可开（本期不实现）
    agent_nominate: bool = False
    api_football_base_url: str = 'https://v3.football.api-sports.io/'
    api_football_key: str | None = Field(default=None, repr=False)
    telegram_api_base_url: str = 'https://api.telegram.org'
    telegram_bot_token: str | None = Field(default=None, repr=False)
    telegram_allowed_chat_ids: str | None = None
    # 推送里的页面链接前缀（2026-10-29 产品形态 Task 9.1）：空＝不加链接、推送逐字照旧；
    # 配了才在末行给出 `{base}/issue/<期>` 之类的绝对地址。只管文本，不改服务绑定。
    # `lan:<端口>`＝发送当下本机的局域网 IP（校园网动态地址池会变，见 decision_web_base_url）；
    # `lan:<端口>@<域名>`＝内网域名（2026-11-02 Jun 定，不上公网）：域名此刻解析到本机 IP 才用域名。
    decision_web_url: str = ''
    # decision-web 绑非本机地址时必填（2026-10-30）：非本机访问先过密码页。见 decision_web_auth。
    decision_web_password: str = Field(default='', repr=False)

    @field_validator('agent_packet_drafter', mode='before')
    @classmethod
    def _drafter_mode(cls, value) -> str:
        mode = str(value or 'off').strip().lower()
        if mode not in ('off', 'shadow', 'live'):
            raise ValueError('agent_packet_drafter 只许 off / shadow / live')
        return mode

    @field_validator('research_lang', mode='before')
    @classmethod
    def _research_lang(cls, value) -> str:
        lang = str(value or 'zh').strip().lower()
        if lang not in ('zh', 'en'):
            raise ValueError('research_lang 只许 zh / en')
        return lang

    @field_validator('production_data_dir')
    @classmethod
    def _production_data_dir_is_absolute(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError('production_data_dir must be absolute')
        return value


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    return AppSettings()


def lan_ip() -> str:
    """本机此刻的局域网 IP（默认路由出口地址，UDP connect 不发包）；取不到 → 空串。"""
    import socket

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('10.255.255.255', 1))
            ip = s.getsockname()[0]
    except OSError:
        return ''
    return '' if ip.startswith('127.') else ip


def resolve(domain: str) -> str:
    """域名此刻解析到的 IPv4；解析不了 → 空串。"""
    import socket

    try:
        return socket.gethostbyname(domain)
    except OSError:
        return ''


def decision_web_lan(value: str | None = None) -> tuple[str, str, str] | None:
    """`lan:<端口>[@<域名>]` → (端口, 域名, 本机 IP)；不是 lan 写法 → None。"""
    value = get_settings().decision_web_url if value is None else value
    if not value.startswith('lan:'):
        return None
    port, _, domain = value[4:].partition('@')
    return port, domain.strip(), lan_ip()


def decision_web_base_url(value: str | None = None) -> str:
    """推送链接前缀。`lan:8787` → `http://<此刻本机局域网 IP>:8787`；`lan:8787@<域名>` → 域名此刻
    解析到本机 IP 时用 `http://<域名>:8787`，否则退回 IP（IP 变了、DNS 还没改，链接照样能开）。
    取不到 IP 就返回空＝不带链接。其余值原样（去尾斜杠）。"""
    value = get_settings().decision_web_url if value is None else value
    lan = decision_web_lan(value)
    if lan is None:
        return value.rstrip('/')
    port, domain, ip = lan
    if not ip:
        return ''
    host = domain if domain and resolve(domain) == ip else ip
    return f'http://{host}:{port}'


