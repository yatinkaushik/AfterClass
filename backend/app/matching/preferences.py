from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.models import Profile

Attribute = Literal["intent", "communication", "languages", "region", "food", "smoking",
                    "drinking", "social_energy", "hobbies", "ambitions", "first_date"]
Choice = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=48)]

INTENTS = ("dating", "friends", "activity_partner", "open_to_anything")
OPTIONS = {
    "intent": INTENTS,
    "communication": ("Texting", "Calls", "In person", "A mix"),
    "smoking": ("Never", "Occasionally", "Regularly"),
    "drinking": ("Never", "Occasionally", "Regularly"),
    "social_energy": ("Quiet time", "A balance", "Group plans"),
}
REUSED = {"intent", "hobbies", "social_energy"}


class AttributeSetting(BaseModel):
    values: list[Choice] = Field(default_factory=list, max_length=5)
    visible: bool = False


class MatchPreference(BaseModel):
    mode: Literal["preferred", "dealbreaker"]
    values: list[Choice] = Field(min_length=1, max_length=5)


class DiscoveryPreferences(BaseModel):
    attributes: dict[Attribute, AttributeSetting] = Field(default_factory=dict)
    matching: dict[Attribute, MatchPreference] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_options(self):
        for key, entry in self.attributes.items():
            if key in REUSED and entry.values:
                raise ValueError(f"Edit {key} in your profile.")
        for entries in (self.attributes, self.matching):
            for key, entry in entries.items():
                if key in OPTIONS and any(value not in OPTIONS[key] for value in entry.values):
                    raise ValueError(f"Choose a listed option for {key}.")
                if len(normalize(entry.values)) != len(entry.values):
                    raise ValueError(f"Remove repeated values for {key}.")
        return self


def normalize(values):
    return {value.strip().casefold() for value in values if value.strip()}


def public_attributes(profile: Profile) -> dict[str, list[str]]:
    attributes = (profile.discovery_json or {}).get("attributes", {})
    public = {
        key: entry["values"] for key, entry in attributes.items()
        if key not in REUSED and entry.get("visible") and entry.get("values")
    }
    if attributes.get("intent", {}).get("visible", True) and profile.intent:
        public["intent"] = [profile.intent]
    if attributes.get("hobbies", {}).get("visible", True) and profile.interests_json:
        public["hobbies"] = profile.interests_json
    energy = (profile.personality_json or {}).get("social_energy")
    if attributes.get("social_energy", {}).get("visible", False) and energy is not None:
        public["social_energy"] = [OPTIONS["social_energy"][0 if energy <= 2 else 2 if energy >= 4 else 1]]
    return public


def preference_matches(owner: Profile, visible: dict[str, list[str]], mode: str) -> list[bool]:
    rules = (owner.discovery_json or {}).get("matching", {})
    return [
        bool(normalize(rule["values"]) & normalize(visible.get(key, [])))
        for key, rule in rules.items() if rule["mode"] == mode
    ]


def allows_dealbreakers(me: Profile, other: Profile) -> bool:
    return all(preference_matches(me, public_attributes(other), "dealbreaker")) and all(
        preference_matches(other, public_attributes(me), "dealbreaker")
    )
