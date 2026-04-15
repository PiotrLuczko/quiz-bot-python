from . import colors

PL_TO_ASCII = str.maketrans({
    "ą": "a", "ć": "c", "ę": "e", "ł": "l", "ń": "n",
    "ó": "o", "ś": "s", "ź": "z", "ż": "z",
})

LETTERS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZąćęłńóśźżĄĆĘŁŃÓŚŻŹ")


def cast_pl_to_ascii(s):
    return s.translate(PL_TO_ASCII)


def is_char(c):
    return c in LETTERS


def max_word_size(text):
    best = 0
    for word in text.split(" "):
        size = sum(1 for c in word if is_char(c))
        if size > best:
            best = size
    return best


def answer_dotted(answer):
    c1 = colors.RED
    c2 = colors.BLUE_NAVY
    current = c1
    out = [current]
    for word in answer.split(" "):
        for letter in word:
            if is_char(letter):
                if current != c2:
                    current = c2
                    out.append(current)
                out.append(".")
            else:
                if current != c1:
                    current = c1
                    out.append(current)
                out.append(letter)
        out.append(" ")
    return "".join(out).strip()


def answer_dotted_number(answer, suggestion_number):
    c1 = colors.RED
    c2 = colors.BLUE_NAVY
    current = colors.BLACK
    out = []
    for word in answer.split(" "):
        letters = list(word)
        n = len(letters)
        remaining = suggestion_number
        for i, letter in enumerate(letters):
            is_last = (i == n - 1)
            if is_last:
                if current != c1:
                    current = c1
                    out.append(current)
                out.append(letter)
            else:
                if i < remaining:
                    if current != c1:
                        current = c1
                        out.append(current)
                    out.append(letter)
                    if not is_char(letter):
                        remaining += 1
                else:
                    if current != c2:
                        current = c2
                        out.append(current)
                    out.append(".")
        out.append(" ")
    return "".join(out).strip()
