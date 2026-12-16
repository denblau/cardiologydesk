# English date formats for the clinic: ISO-style short dates, 24-hour times
# and Monday-first weeks, matching the Romanian pages and the schedule.
# Only display formats are set; input formats keep Django's defaults.
DATE_FORMAT = "j M Y"
DATETIME_FORMAT = "j M Y, H:i"
TIME_FORMAT = "H:i"
YEAR_MONTH_FORMAT = "F Y"
MONTH_DAY_FORMAT = "j F"
SHORT_DATE_FORMAT = "Y-m-d"
SHORT_DATETIME_FORMAT = "Y-m-d H:i"
FIRST_DAY_OF_WEEK = 1
