# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

from django import template

from hospital import money

register = template.Library()
register.filter('money', money.show)
