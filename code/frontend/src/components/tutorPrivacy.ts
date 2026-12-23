// Match tutor_boundary.py without normalizing unrelated characters in the question.
const privateNumber =
    /(?<![0-9])(?:[1-9][0-9]{5}(?:19|20)[0-9]{9}[0-9Xx]|(?:\+?86[ -]?)?1[3-9][0-9][ -]?[0-9]{4}[ -]?[0-9]{4})(?![0-9])/g;

export function maskTutorNumbers(text: string) {
    const normalized = text.replace(/[０-９Ｘｘ＋－　]/g, (ch) => ch.normalize("NFKC"));
    let result = "";
    let start = 0;
    for (const match of normalized.matchAll(privateNumber)) {
        result += text.slice(start, match.index) + "[隐私已隐藏]";
        start = match.index! + match[0].length;
    }
    return result + text.slice(start);
}
