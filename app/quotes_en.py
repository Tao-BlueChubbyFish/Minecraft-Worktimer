"""英文文案池：不是把中文逐句翻译，而是按同样的语气重写一遍。

英文版的分寸和中文一致：自嘲处境、不贬低人、不喊口号。句子控制在 3~6 个词，
因为顶栏只有 150px 宽，长了会降字号。
"""
from __future__ import annotations

GREET = {
    "before": ("Not yet", "Almost", "Sip first", "Standing by",
               "Body here, mind later", "Waiting", "Clock's slow"),
    "early": ("Starting", "Fresh start", "Easy does it", "First block",
              "Morning", "Coffee first", "Clock in",
              "One day, one brick", "Pretend to work", "New shift"),
    "midday": ("Half a morning", "Hold on", "Still early", "No rush",
               "Slacking", "Acting busy", "Mind elsewhere",
               "Fake thinking", "Hands moving, me gone"),
    "lunch": ("Lunch first", "Break time", "Nap a bit", "Off the screen",
              "Food over work", "Recharge", "Put the phone down"),
    "afternoon": ("Hardest stretch", "Afternoon", "Drink water", "Stand up",
                  "Halfway there", "Don't push", "Eyes fighting",
                  "Second coffee", "Running on will", "Sleepy"),
    "late": ("Almost out", "Wrapping up", "Last block", "Steady",
             "Full speed", "One more push", "Nearly there",
             "Tidy the desk", "Not a good time for a meeting"),
    "overtime": ("Past clock-out", "Time to go", "Still here", "Dark out",
                 "Me again", "Lights still on", "Only me left",
                 "Home by now?", "Everyone else left"),
    "weekend": ("Day off", "No work today", "Stay in bed", "Don't think of work",
                "Bed is mine", "Don't call", "Lying down",
                "Pretending I'm free", "Work can wait"),
    "unset": ("Set your start", "When did you come in?", "One field",
              "Clock in first", "Fill the time", "Start time?"),
    "home": ("Done for today", "That's it", "See you", "Offline",
             "Off duty", "Gone", "Phone muted", "Don't call me"),
}

MILESTONE = {
    0.25: ("A quarter", "First stretch", "Quarter in", "Still alive",
           "Bar moved", "Past the hump"),
    0.75: ("Three quarters", "Almost", "Little left", "Legs numb",
           "Holding up", "One more push"),
    0.90: ("Nearly done", "Last block", "Hang on", "No overtime",
           "Steady hands", "Almost home"),
}

WORK_QUOTES = (
    "Start before you feel ready",
    "Just sit down first",
    "Three minutes in, momentum takes over",
    "You don't need a reason to begin",
    "Small steps still count",
    "Done is better than perfect",
    "One task at a time",
    "Finish the boring part first",
    "Write it down, then do it",
    "The first draft is allowed to be bad",
    "Progress hides in unglamorous hours",
    "Nobody sees the editing",
    "Take the break before you need it",
    "Stand up every hour",
    "Drink water, not just coffee",
    "Your back will thank you later",
    "Tidy the desk, tidy the head",
    "Half of it is just showing up",
    "Slow is smooth, smooth is fast",
    "You can stop at a good point",
    "Leave a note for tomorrow's you",
    "Say no once today",
    "Not every message needs an answer now",
    "Close the extra tabs",
    "The clock moves whether you watch or not",
    "Finish one thing before starting three",
    "Being tired is not being lazy",
    "Boring work is still work",
    "Something is better than nothing",
    "You did more than it looks",
    "Rest is part of the job",
    "Tomorrow starts again at zero",
    "Keep the lamp small and the list shorter",
    "Ship the small thing",
    "Good enough, then improve",
    "One more paragraph",
    "Half an hour is enough to start",
    "You are allowed to work slowly",
    "The list is a tool, not a judge",
    "Leave something for the morning",
)

PLANK = ("Off now", "Done", "Clock out", "That's it", "Leaving",
         "Gone", "Bye", "Off duty", "See ya", "Signing off", "Out")

CHEER = ("Get home safe", "Good work today", "See you tomorrow", "Rest well",
         "Go home", "Shift's over", "You survived", "Nice one",
         "Back tomorrow", "Walk slow", "Don't look back")
