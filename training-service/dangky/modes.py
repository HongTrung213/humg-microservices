# -*- coding: utf-8 -*-
"""Shared roster values. A blank mode is reserved for historical campaigns."""
import re
import unicodedata
from django.db import models


class LearningMode(models.TextChoices):
    OFFLINE = "OFFLINE", "Trực tiếp"
    ONLINE = "ONLINE", "Trực tuyến"


def plain(value):
    text = unicodedata.normalize("NFD", str(value).lower().replace("đ", "d"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def mode_for(value):
    return {
        "hoc truc tiep": "OFFLINE", "truc tiep": "OFFLINE", "offline": "OFFLINE",
        "hoc truc tuyen": "ONLINE", "truc tuyen": "ONLINE", "online": "ONLINE",
    }.get(plain(value), "")


def phone_for(value):
    text = re.sub(r"[\s().-]", "", str(value))
    if re.fullmatch(r"\+?84[35789][0-9]{8}", text):
        text = "0" + text[-9:]
    elif re.fullmatch(r"[35789][0-9]{8}", text):
        text = "0" + text
    return text if re.fullmatch(r"0[35789][0-9]{8}", text) else ""
