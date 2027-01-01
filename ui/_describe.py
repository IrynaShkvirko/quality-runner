"""A run described in words, as the page takes it: "test PROJ-12 on local in web, the change is in <PR link>".

The command still gets its arguments, read by ``run-args.py`` as ever: they are picked out of the words here (the ticket
or pull request, the platform, the environment), and the words themselves go to the run as the owner's notes. A command
typed as on the command line is passed on unchanged. The command line itself takes no descriptions.
"""
from __future__ import annotations

import re
import shlex

import _config
import _envs
import _prref

SHORT = 6    # words: a feature name this long or shorter needs no reading
MAX_NAME = 8
FLAG = re.compile(r"(?<!\S)(?:--(?:env|gates)(?:=|\s+)|(?:env|gates)=)\S+")
PULL = re.compile(r"https?://[^\s,;]+/pull/\d+|(?<![\w./-])[\w.-]+/[\w.-]+#\d+")
URL = re.compile(r"https?://[^\s,;]+")
ASKS = re.compile(r"^(?:please\s+)?(?:test|check|verify|qa)\b", re.I)
UNNAMED = re.compile(r"\b(?:jira|ticket|issue|pr|pull request)\b", re.I)    # spoken of, but not said which
FILLER = re.compile(r"^(?:(?:please|test|check|verify|qa|the|a|an|feature)\b\s*)+", re.I)


class Unclear(Exception):
    pass


def _environment(cfg: _config.Config, text: str) -> tuple[str, str]:
    """``(name, text without the words that named it)``. "on local" and "local environment" name one; "not on prod"
    does not, and neither does a word that only happens to be an environment's name in a long sentence."""
    short = len(text.split()) <= SHORT
    found: dict[str, str] = {}
    for name in _envs.env_names(cfg):
        word = rf"(?<![\w-]){re.escape(name)}(?![\w-])"
        kind = r"(?:\s+env(?:ironment)?\b)"
        forms = [rf"\b(?:on|in|against|at)\s+(?:the\s+)?{word}{kind}?", rf"{word}{kind}", *([word] if short else [])]
        for match in re.finditer("|".join(forms), text, re.I):
            if not re.search(r"(?:\bnot|\bnever|\bno|n't)\s+(?:\w+\s+)?$", text[:match.start()], re.I):
                found[name] = match.group(0)
                break
    if len(found) > 1:
        raise Unclear(f"two environments are named ({', '.join(found)}): say which one to test on")
    if not found:
        return "", text
    name, said = next(iter(found.items()))
    return name, text.replace(said, " ", 1)


def _platform(text: str) -> str:
    named = {word for word in ("web", "mobile") if re.search(rf"(?<![\w-]){word}(?![\w-])", text, re.I)}
    return "both" if len(named) == 2 else next(iter(named), "")


def _references(cfg: _config.Config, text: str) -> tuple[str, str]:
    """``(what the run is about, '' when the words name neither a ticket nor a pull request, the words left over)``.
    A ticket wins over a pull request: the other one stays in the notes."""
    pulls = PULL.findall(text)
    rest = PULL.sub(" ", text)
    urls = [url.rstrip(".)") for url in URL.findall(rest)]
    rest = URL.sub(" ", rest)
    pattern = _prref.key_regex(cfg)
    tickets = {key: url for url in urls if (keys := pattern.findall(url)) for key in keys[-1:]}
    for key in pattern.findall(rest):
        tickets.setdefault(key, key)
    rest = pattern.sub(" ", rest)
    for what, found in (("tickets", list(tickets.values())), ("pull requests", list(dict.fromkeys(pulls)))):
        if len(found) > 1:
            raise Unclear(f"several {what} are named ({', '.join(found)}): one run tests one")
        if found:
            return found[0], rest
    return "", rest


def command(cfg: _config.Config, line: str, more: str = "") -> tuple[str, str]:
    """``(arguments, description)``: the description is '' when ``line`` already is a command. ``more`` holds the lines
    after the first, where a ticket or a link may be too."""
    flags = FLAG.findall(line)
    words = FLAG.sub(" ", line)
    given_env = any("env" in flag.split("=")[0].split()[0] for flag in flags)
    env, unnamed = ("", words) if given_env else _environment(cfg, words)
    what, rest = _references(cfg, unnamed)
    others = [word for word in rest.split() if word.lower() not in ("web", "mobile", "both")]
    plain = not env and not ASKS.match(words.strip()) and len(others) <= (0 if what else SHORT)
    if plain and (what or others):
        return line, ""
    if not what:
        what, _ = _references(cfg, more)
    if not what:
        if UNNAMED.search(unnamed):
            raise Unclear("which ticket or pull request? Add its key or link")
        named = re.sub(r"(?<![\w-])(?:web|mobile|both)(?![\w-])", " ", unnamed, flags=re.I)
        named = re.sub(r"\b(?:on|in)\s*(?=$|[,.;])", " ", " ".join(named.split()), flags=re.I)
        what = " ".join(FILLER.sub("", named.strip(" ,.;")).split()[:MAX_NAME]).strip(" ,.;")
        if not what:
            raise Unclear("give a ticket key, a pull request link or a feature name")
    parts = [shlex.quote(what) if " " in what else what, _platform(words), f"--env {env}" if env else "", *flags]
    # the page's own gates switch is a flag, not part of what was said
    return " ".join(part for part in parts if part), " ".join(FLAG.sub(" ", line).split())
