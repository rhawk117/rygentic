"""A host agent that answers packets by comparing words."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from packages.skilltool.tests.fakes import overlapping_skills, words

if TYPE_CHECKING:
    from rygentic_skilltool.tune.schemas import JudgePacket, ProposePacket

type JudgeAnswer = dict[str, list[str]]


def union_of_words(texts: tuple[str, ...]) -> frozenset[str]:
    return frozenset(word for text in texts for word in words(text))


@dataclass(slots=True, kw_only=True, frozen=True)
class ScriptedAgent:
    proposals: list[ProposePacket] = field(default_factory=list)

    def judge(self, packet: JudgePacket) -> JudgeAnswer:
        return {
            key: overlapping_skills(packet.skills, request)
            for key, request in packet.requests.items()
        }

    def propose(self, packet: ProposePacket) -> str:
        self.proposals.append(packet)
        current = words(packet.current)
        gained = union_of_words(packet.missed)
        lost = union_of_words(packet.false_triggers)
        drafts = ((current | gained) - lost, current | gained, current - lost)
        tried = {packet.current, *packet.rejected}
        fresh = (f'Use for {" ".join(sorted(draft))}.' for draft in drafts)
        fallback = f'{packet.current} Attempt {len(tried)}.'
        return next((text for text in fresh if text not in tried), fallback)
