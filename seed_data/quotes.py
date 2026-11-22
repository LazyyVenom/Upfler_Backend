from dataclasses import dataclass

from app.models.quotes import QuoteCategory

WISDOM = QuoteCategory.WISDOM
SPIRIT = QuoteCategory.SPIRIT
GENERAL = QuoteCategory.GENERAL


@dataclass(frozen=True)
class QuoteSeed:
    text: str
    author: str | None
    category: QuoteCategory


QUOTES: list[QuoteSeed] = [
    QuoteSeed("The unexamined life is not worth living.", "Socrates", WISDOM),
    QuoteSeed("We suffer more from imagination than from reality.", "Seneca", WISDOM),
    QuoteSeed("Learning is a lifelong habit, not a phase you grow out of.", None, WISDOM),
    QuoteSeed("Wisdom is rarely luck. It is mostly practice.", None, WISDOM),
    QuoteSeed(
        "If one does not know to which port one is sailing, no wind is favorable.", "Seneca", WISDOM
    ),
    QuoteSeed(
        "Such as are thy habitual thoughts, such also will be the character of thy mind; for the soul is dyed by the thoughts.",
        "Marcus Aurelius",
        WISDOM,
    ),
    QuoteSeed(
        "Very little indeed is necessary for living a happy life.", "Marcus Aurelius", WISDOM
    ),
    QuoteSeed(
        "Loss is nothing else than change. But the universal nature delights in change.",
        "Marcus Aurelius",
        WISDOM,
    ),
    QuoteSeed(
        "It is impossible for a man to begin to learn that which he thinks that he knows.",
        "Epictetus",
        WISDOM,
    ),
    QuoteSeed("No man is free who is not master of himself.", "Epictetus", WISDOM),
    QuoteSeed(
        "When you know a thing, to hold that you know it; and when you do not know a thing, to allow that you do not know it; this is knowledge.",
        "Confucius",
        WISDOM,
    ),
    QuoteSeed(
        "Learning without thought is labor lost; thought without learning is perilous.",
        "Confucius",
        WISDOM,
    ),
    QuoteSeed("When we see men of worth, we should think of equaling them.", "Confucius", WISDOM),
    QuoteSeed(
        "He who knows other men is discerning; he who knows himself is intelligent.",
        "Lao Tzu",
        WISDOM,
    ),
    QuoteSeed("The roots of education are bitter, but the fruit is sweet.", "Aristotle", WISDOM),
    QuoteSeed(
        "For the things we have to learn before we can do them, we learn by doing them.",
        "Aristotle",
        WISDOM,
    ),
    QuoteSeed("The years teach much which the days never know.", "Ralph Waldo Emerson", WISDOM),
    QuoteSeed("Things do not change; we change.", "Henry David Thoreau", WISDOM),
    QuoteSeed(
        "Our life is frittered away by detail. Simplify, simplify.", "Henry David Thoreau", WISDOM
    ),
    QuoteSeed(
        "Talent is formed in stillness, character in the stream of the world.",
        "Johann Wolfgang von Goethe",
        WISDOM,
    ),
    QuoteSeed("Read something old today. Old ideas have survived for a reason.", None, WISDOM),
    QuoteSeed(
        "You are not the same person who started this habit. That is the point.", None, WISDOM
    ),
    QuoteSeed(
        "There is no greatness where there is not simplicity, goodness, and truth.",
        "Leo Tolstoy",
        WISDOM,
    ),
    QuoteSeed("Practice is the best of all instructors.", "Publilius Syrus", WISDOM),
    QuoteSeed("Every page you read today is a conversation with a wiser you.", None, WISDOM),
    QuoteSeed("Curiosity is a quiet kind of courage. Ask one more question.", None, WISDOM),
    QuoteSeed("Write down what you learned. Memory is a leaky bucket.", None, WISDOM),
    QuoteSeed("A good question is worth more than a quick answer.", None, WISDOM),
    QuoteSeed("Understanding grows in the pauses between doing.", None, WISDOM),
    QuoteSeed("Notice what drains you and what fills you. Then choose.", None, WISDOM),
    QuoteSeed("The mind is a garden. What you tend is what grows.", None, WISDOM),
    QuoteSeed("Reflection turns experience into insight.", None, WISDOM),
    QuoteSeed("Learn one small thing today and teach it to someone tomorrow.", None, WISDOM),
    QuoteSeed("You do not need all the answers, only the next good question.", None, WISDOM),
    QuoteSeed("Slow reading beats fast forgetting.", None, WISDOM),
    QuoteSeed(
        "Look back at last week. What would you keep, and what would you drop?", None, WISDOM
    ),
    QuoteSeed("Mistakes are tuition. Make sure you collect the lesson.", None, WISDOM),
    QuoteSeed("Knowledge compounds, just like good habits do.", None, WISDOM),
    QuoteSeed("Be a beginner on purpose. It is where all experts started.", None, WISDOM),
    QuoteSeed("Clarity comes from writing things down, not from thinking harder.", None, WISDOM),
    QuoteSeed("The journey of a thousand li commences with a single step.", "Lao Tzu", SPIRIT),
    QuoteSeed(
        "He who overcomes others is strong; he who overcomes himself is mighty.", "Lao Tzu", SPIRIT
    ),
    QuoteSeed(
        "First say to yourself what you would be; and then do what you have to do.",
        "Epictetus",
        SPIRIT,
    ),
    QuoteSeed(
        "Practice yourself, for heaven's sake, in little things; and thence proceed to greater.",
        "Epictetus",
        SPIRIT,
    ),
    QuoteSeed(
        "No longer talk at all about the kind of man that a good man ought to be, but be such.",
        "Marcus Aurelius",
        SPIRIT,
    ),
    QuoteSeed(
        "In the morning when thou risest unwillingly, let this thought be present: "
        "I am rising to the work of a human being.",
        "Marcus Aurelius",
        SPIRIT,
    ),
    QuoteSeed("While we are postponing, life speeds by.", "Seneca", SPIRIT),
    QuoteSeed(
        "Begin at once to live, and count each separate day as a separate life.", "Seneca", SPIRIT
    ),
    QuoteSeed(
        "We become just by doing just acts, temperate by doing temperate acts, brave by doing brave acts.",
        "Aristotle",
        SPIRIT,
    ),
    QuoteSeed("The beginning is the most important part of any work.", "Plato", SPIRIT),
    QuoteSeed("He who has begun has half done. Dare to be wise; begin!", "Horace", SPIRIT),
    QuoteSeed("They can because they think they can.", "Virgil", SPIRIT),
    QuoteSeed("Dripping water hollows out a stone.", "Ovid", SPIRIT),
    QuoteSeed("Little strokes fell great oaks.", "Benjamin Franklin", SPIRIT),
    QuoteSeed("Diligence is the mother of good luck.", "Benjamin Franklin", SPIRIT),
    QuoteSeed("Well done is better than well said.", "Benjamin Franklin", SPIRIT),
    QuoteSeed("Nothing great was ever achieved without enthusiasm.", "Ralph Waldo Emerson", SPIRIT),
    QuoteSeed("Do the thing, and you shall have the power.", "Ralph Waldo Emerson", SPIRIT),
    QuoteSeed(
        "It is not enough to know, we must also apply; it is not enough to will, we must also do.",
        "Johann Wolfgang von Goethe",
        SPIRIT,
    ),
    QuoteSeed(
        "Habit is habit, and not to be flung out of the window by any man, but coaxed down-stairs a step at a time.",
        "Mark Twain",
        SPIRIT,
    ),
    QuoteSeed(
        "Courage is resistance to fear, mastery of fear, not absence of fear.", "Mark Twain", SPIRIT
    ),
    QuoteSeed(
        "The strongest of all warriors are these two: Time and Patience.", "Leo Tolstoy", SPIRIT
    ),
    QuoteSeed(
        "Genius is one percent inspiration and ninety-nine percent perspiration.",
        "Thomas Edison",
        SPIRIT,
    ),
    QuoteSeed(
        "Our doubts are traitors, and make us lose the good we oft might win, by fearing to attempt.",
        "William Shakespeare",
        SPIRIT,
    ),
    QuoteSeed("Slow and steady wins the race.", None, SPIRIT),
    QuoteSeed("Show up today. Tomorrow will thank you.", None, SPIRIT),
    QuoteSeed("A streak is just a promise you keep one day at a time.", None, SPIRIT),
    QuoteSeed("Small steps still move you forward.", None, SPIRIT),
    QuoteSeed("Done is a feeling worth chasing. Finish one thing.", None, SPIRIT),
    QuoteSeed("Missed a day? Begin again. That is the whole trick.", None, SPIRIT),
    QuoteSeed("Effort counts even when nobody is watching.", None, SPIRIT),
    QuoteSeed("Consistency beats intensity when the race is long.", None, SPIRIT),
    QuoteSeed("Two minutes of starting beats two hours of planning.", None, SPIRIT),
    QuoteSeed("You are building something every time you show up.", None, SPIRIT),
    QuoteSeed("Progress loves company. Keep yours going.", None, SPIRIT),
    QuoteSeed("Hard days count double. Do a little anyway.", None, SPIRIT),
    QuoteSeed("Motivation starts the engine; habit keeps it running.", None, SPIRIT),
    QuoteSeed("Be proud of the reps nobody claps for.", None, SPIRIT),
    QuoteSeed("Keep the promise small enough to keep every day.", None, SPIRIT),
    QuoteSeed("The work you do today is the head start you get tomorrow.", None, SPIRIT),
    QuoteSeed("Lost time is never found again.", "Benjamin Franklin", GENERAL),
    QuoteSeed(
        "Dost thou love life? Then do not squander time, for that's the stuff life is made of.",
        "Benjamin Franklin",
        GENERAL,
    ),
    QuoteSeed(
        "Early to bed and early to rise, makes a man healthy, wealthy, and wise.",
        "Benjamin Franklin",
        GENERAL,
    ),
    QuoteSeed("Have you somewhat to do tomorrow, do it today.", "Benjamin Franklin", GENERAL),
    QuoteSeed("Haste makes waste.", None, GENERAL),
    QuoteSeed(
        "Hide not your talents. They for use were made. What's a sundial in the shade?",
        "Benjamin Franklin",
        GENERAL,
    ),
    QuoteSeed("Procrastination is the thief of time.", "Edward Young", GENERAL),
    QuoteSeed("Time is not short. It is spent. Spend some of today on purpose.", None, GENERAL),
    QuoteSeed("Confine thyself to the present.", "Marcus Aurelius", GENERAL),
    QuoteSeed(
        "If it is not right, do not do it; if it is not true, do not say it.",
        "Marcus Aurelius",
        GENERAL,
    ),
    QuoteSeed("Do your part well and let the rest of the day be what it will be.", None, GENERAL),
    QuoteSeed("Handle the hard thing while it is still small.", None, GENERAL),
    QuoteSeed(
        "The superior man is modest in his speech, but exceeds in his actions.",
        "Confucius",
        GENERAL,
    ),
    QuoteSeed(
        "Write it on your heart that every day is the best day in the year.",
        "Ralph Waldo Emerson",
        GENERAL,
    ),
    QuoteSeed("Finish every day and be done with it.", "Ralph Waldo Emerson", GENERAL),
    QuoteSeed(
        "Trust thyself: every heart vibrates to that iron string.", "Ralph Waldo Emerson", GENERAL
    ),
    QuoteSeed(
        "It is not enough to be busy; so are the ants. The question is: what are we busy about?",
        "Henry David Thoreau",
        GENERAL,
    ),
    QuoteSeed(
        "As if you could kill time without injuring eternity.", "Henry David Thoreau", GENERAL
    ),
    QuoteSeed(
        "If one advances confidently in the direction of his dreams, and endeavors to live the life which he has imagined, he will meet with a success unexpected in common hours.",
        "Henry David Thoreau",
        GENERAL,
    ),
    QuoteSeed(
        "Always do right. This will gratify some people and astonish the rest.",
        "Mark Twain",
        GENERAL,
    ),
    QuoteSeed(
        "Make a little room for beauty every day: a song, a poem, a view worth stopping for.",
        None,
        GENERAL,
    ),
    QuoteSeed("Do not spoil what you have by desiring what you have not.", "Epicurus", GENERAL),
    QuoteSeed("Rest is part of the work, not a break from it.", None, GENERAL),
    QuoteSeed("Drink some water. Your future self is mostly water too.", None, GENERAL),
    QuoteSeed("Make today a little better than yesterday. That is enough.", None, GENERAL),
    QuoteSeed("Plan the day before the day plans you.", None, GENERAL),
    QuoteSeed("Celebrate small wins. They add up to big ones.", None, GENERAL),
    QuoteSeed("Your phone can wait. Your goals have been waiting longer.", None, GENERAL),
    QuoteSeed("A tidy space makes room for a clear head.", None, GENERAL),
    QuoteSeed("Be kind to yourself on the slow days.", None, GENERAL),
    QuoteSeed("One focused hour beats a distracted afternoon.", None, GENERAL),
    QuoteSeed("Say no to one thing today so you can say yes to what matters.", None, GENERAL),
    QuoteSeed("Take a walk. Good ideas like to move.", None, GENERAL),
    QuoteSeed("Sleep is the habit that powers every other habit.", None, GENERAL),
    QuoteSeed("Gratitude turns what you have into enough.", None, GENERAL),
    QuoteSeed("The best time to start was earlier. The next best time is now.", None, GENERAL),
    QuoteSeed("Check in with yourself before you check your messages.", None, GENERAL),
    QuoteSeed("Small routines make big lives.", None, GENERAL),
    QuoteSeed("Breathe in, breathe out, and pick the next small task.", None, GENERAL),
    QuoteSeed("You do not have to do it all. Just do the next right thing.", None, GENERAL),
]
