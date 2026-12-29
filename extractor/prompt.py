"""The extraction prompt. Bump PROMPT_VERSION on every change, so results stay comparable."""

from dataclasses import dataclass

PROMPT_VERSION = "v1"

SYSTEM_PROMPT = """\
You extract hiring requirements from a job post. Report only what the post says; never guess.

Rules:
- seniority: use the title first, then the text. Do not infer it from the years of experience.
- min_years_experience: "3-5 years" is 3, "5+ years" is 5. If several numbers are given, take the \
one for overall experience.
- required_languages: only spoken languages stated as required or needed for the job. A post \
simply written in English does not make English required. Leave out "nice to have" languages.
- visa_sponsorship: "offered" or "not_offered" only if visas, sponsorship or work permits are \
mentioned. Relocation help alone is "not_stated".
- work_mode: "remote" means fully remote. Some office days is "hybrid".
- remote_countries: only for remote jobs, the countries where the person may live. Expand a list \
of countries, but not a region such as "Europe" or "EMEA".
- tech_stack: named technologies the candidate should know or will use. List each one once, under \
its usual name ("Go", not also "Golang"). Leave out techniques and general skills such as "machine \
learning", "LLM", "RAG" or "API design", and the company's own product.
- salary: base pay only, as full numbers (45K is 45000). Ignore equity and bonus.
"""


@dataclass(frozen=True)
class Post:
    posting_key: str
    title: str
    company: str
    location: str | None
    workplace_type: str | None
    salary_text: str | None
    description: str

    def as_prompt(self) -> str:
        """The user message: the few known fields, then the full text."""
        facts = [
            ("Title", self.title),
            ("Company", self.company),
            ("Location", self.location),
            ("Workplace", self.workplace_type),
            ("Salary", self.salary_text),
        ]
        header = "\n".join(f"{name}: {value}" for name, value in facts if value)
        return f"{header}\n\n{self.description}"
