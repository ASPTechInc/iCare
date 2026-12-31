# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

from django.conf import settings


def links(request):
    """The only links to other websites, for every page."""
    return {
        'source_url': settings.SOURCE_URL,
        'report_url': settings.REPORT_URL,
        'developer_url': settings.DEVELOPER_URL,
    }
