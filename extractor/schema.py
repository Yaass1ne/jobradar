"""What we extract from a post. The prompt, the training data and the scores all use this schema."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Salary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_amount: float | None
    max_amount: float | None
    currency: str = Field(description="ISO 4217 code, for example EUR")
    period: Literal["hour", "day", "month", "year"]


class JobRequirements(BaseModel):
    # No field has a default: the model must always answer, using null, [] or "not_stated".
    model_config = ConfigDict(extra="forbid")

    seniority: Literal["intern", "junior", "mid", "senior", "lead", "not_stated"] = Field(
        description="From the title first, then the text. lead covers staff, principal and managers"
    )
    min_years_experience: int | None = Field(
        description="Smallest number of years required, null if no number is given"
    )
    required_languages: list[str] = Field(
        description="ISO 639-1 codes of spoken languages explicitly required, for example en, fr"
    )
    visa_sponsorship: Literal["offered", "not_offered", "not_stated"]
    work_mode: Literal["onsite", "hybrid", "remote", "not_stated"]
    remote_countries: list[str] = Field(
        description="ISO 3166-1 alpha-2 codes a remote worker may live in, [] if not remote or open"
    )
    tech_stack: list[str] = Field(
        description="Languages, frameworks, tools and cloud platforms the candidate should know"
    )
    salary: Salary | None = Field(description="Base salary, null if no amount is given")
