BOLD = "\x02"
ITALIC = "\x1D"
UNDERLINE = "\x1F"
RESET = "\x0F"


def color(code):
    return f"\x03{code}"


WHITE = color("00")
BLACK = color("01")
BLUE_NAVY = color("02")
GREEN = color("03")
RED = color("04")
BROWN = color("05")
PURPLE = color("06")
ORANGE = color("07")
YELLOW = color("08")
LIGHT_GREEN = color("09")
BLUE_CYAN = color("10")
LIGHT_CYAN = color("11")
LIGHT_BLUE = color("12")
PINK = color("13")
GREY = color("14")
LIGHT_GREY = color("15")
