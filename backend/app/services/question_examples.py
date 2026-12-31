"""Example questions per workflow. A question that no fixed rule recognizes is compared with these.

These are examples to match against, not a trained model. Add real questions that were
understood wrongly here, then run `python -m app.evaluation`.
"""

EXAMPLES: dict[str, str] = {
    "REPOSITORY_OVERVIEW": """
in one sentence what does the author want to achieve with this code
my manager asked what our tool does help me answer
is this a library or a full application
which database and web framework are used
teach me the basics of this codebase
mujhe is code ke baare mein samjha do
what is this
what is this thing
what am i looking at here
tell me about this project
describe the software
what is this software for
what problem does it solve
who uses this and why
who is this for
why does this project exist
what is the purpose of this code
walk me through the project
give me a tour
introduce me to the code base
i am new here help me understand it
i just joined the team what do i need to know
i just cloned this
what can i do with this tool
what features does it have
which programming languages is it written in
what language is this
is it python or java
what is it built with
which frameworks and libraries does it use
what are the key folders
which files should i read first
summarize the project in simple words
explain it like i am a beginner
ye project kya hai
ye project kya karta hai
yeh repo kis kaam ka hai
is project ke baare mein batao
project samjhao
""",
    "ARCHITECTURE": """
which folders depend on each other
can i see a chart of the code
if i touch the core files what else is affected
is the code split into clean layers
files aapas mein kaise connected hain
how is the code organized
how is the code laid out
how is the project structured
show me the module structure
show the structure of the code
show how the services are wired together
how do the pieces fit together
what imports what
which modules use each other
which module does everything depend on
what is the most central file
what is at the core of the system
which parts talk to the database
which components call the api
are there import cycles
are there circular imports
draw a map of the code
draw a picture of the system
what are the layers
how tightly coupled is the code
which parts would be affected if i change the core module
how does data flow through the system
code ka structure samjhao
code ka structure kaisa hai
architecture dikhao
modules kaise jude hain
""",
    "TOP_PRIORITIES": """
which bug should i pick up this morning
what would make our users happiest if we fixed it
rank the open work by importance
what must be done before anything else
abhi sabse urgent kya hai
what should i do next
what is the next best thing to fix
where should the team spend its time
where should we focus
what needs my attention
what needs attention right now
what is on fire
what is hurting users the most
what are the biggest problems
what is the worst bug
which bugs are the most serious
which issue matters most
give me three things to do today
give me a todo list
i only have an hour what do i do
what can not wait
anything urgent
anything critical open
what should we tackle in the next sprint
which problems block our users
plan my day
what would you fix
sabse pehle kya fix karu
sabse pehle kya karna chahiye
sabse important kaam kya hai
aaj kya karu
sabse bada problem kya hai
kaunsa issue sabse zaroori hai
""",
    "SECURITY_REVIEW": """
are there reports about stolen accounts
could a stranger read other peoples data
did we accidentally publish a key
kisi ka data chori ho sakta hai kya
is this safe to use
could someone hack this
can someone break in
can an attacker get in
has someone reported a hole that lets people in
is anything here dangerous
is customer data at risk
is user data exposed
is there any private data exposed
do we leak passwords or tokens
are there keys or passwords in the code
did someone commit a secret
any known exploits
any cve affecting us
are there unsafe parts
is the login secure
show reports about attacks
what are the risks for our users data
koi security problem hai kya
kya ye safe hai
kya password leak ho raha hai
security check karo
koi hack kar sakta hai kya
""",
    "RELEASE_ANALYSIS": """
would you put this in front of customers tomorrow
what still has to happen before the next version goes out
are users complaining since the last update
kya aaj deploy karna theek rahega
can we ship
can we ship today
are we good to go live
are we ready to launch
is it ready for production
should we hold back the deployment
should i deploy this
can i publish a new version
what is stopping us from tagging a new version
what blocks the next version
what is left before we ship
did the last version break something
did the upgrade introduce new bugs
did the update cause problems
what went wrong with the last version
what broke in the newest version
which problems started after the update
is the latest version stable
should i upgrade
should we roll back
kya release ke liye ready hai
kya hum release kar sakte hain
release kar du kya
naye version mein kya toota
update ke baad kya kharab hua
""",
    "DUPLICATE_ANALYSIS": """
which tickets say the same thing in different words
can i close some issues because others cover them
do issues ek hi cheez ke baare mein hain kya
are any tickets the same
which reports describe the same thing
are people reporting the same problem
are people filing the same complaint again and again
has this been reported before
has this bug been reported twice
which issues could be merged into one
which issues can be combined
which issues overlap
which issues are about the same problem
group related issues
find repeated reports
which tickets are copies
are there identical issues
kaunse issues duplicate hain
kaunse issues same hain
kya koi issue do baar report hua hai
ek jaise issues dikhao
""",
    "NEEDS_INFORMATION": """
which issues can nobody work on because facts are absent
who forgot to say which version they use
kaunse reporter se aur details maangni hain
which tickets are too vague
which reports are too vague to act on
which reports are too thin
which issues lack detail
which bug reports can not be reproduced
which issues are missing steps
which issues do not say what is wrong
which reporters should i ask for more facts
who do i need to ask for more details
which issues are unclear
what do we still need to know from reporters
which reports are poorly written
which issues have no reproduction steps
where do we need an answer from the author
kis issue mein jankari kam hai
kis issue mein details nahi hai
kaunsa issue adhura hai
kaunse issue clear nahi hain
""",
    "MAINTAINER_BRIEF": """
i was on vacation what is different now
write three lines about our progress for the team chat
what did the team finish in the past week
kal se ab tak kya kya hua
what happened
what happened yesterday
what happened in the last few days
what has happened since monday
what did i miss
what did i miss while i was away
bring me up to speed
get me up to date
recap the past few days
what did we do in the last seven days
what has the team done lately
what was merged and closed recently
give me a status update
write a summary for the standup
any news
what moved forward this month
is hafte kya hua
pichle hafte kya hua
kya naya hai
kal se kya badla
haal hi mein kya hua
""",
    "MAINTENANCE": """
which part of the code will bite us later
do we have enough tests
is any library we use out of date
kaunsi library purani ho gayi hai
what code should we clean up
what needs cleaning up
where would refactoring pay off
what should be refactored
which files are too big
which files have become too long
which files are messy
which files change too often
which parts have no tests
what is not tested
is the test coverage poor
what has been left to rot
what is old and forgotten
which code is hard to maintain
are the dependencies old
are our packages up to date
do we pin our packages
do we need to update libraries
are there leftover todo comments
where is the documentation lacking
what is missing in this repository
is there dead code
code mein kya saaf karna chahiye
kaunsa code purana hai
kaunsi files bahut badi hain
tests kahan nahi hain
""",
    "PR_ANALYSIS": """
which branches from outside people should we accept
what is stuck in code review
kaunsa pull request merge karna safe hai
what is waiting to be merged
what can be merged
which changes are waiting for review
which contributions need a reviewer
what should i review
which change should i review first
is any open change dangerous
is any open change likely to break things
which open changes are risky
what are contributors working on
is there anything ready to merge
which merge requests are open
how many changes are open
kaunsa pr risky hai
kaunse pr open hain
kaunsa pr pehle review karu
kya merge kar sakte hain
""",
    "HEALTH_EXPLANATION": """
do people get replies to their issues in time
on a scale from 1 to 100 how are we doing
is this project in good shape
how is the project doing
how well is this project looked after
is this project well maintained
is this project still alive
is it still maintained
is this project active
is the project abandoned
rate this repository
give it a grade
how good is this repository
do maintainers answer quickly
how fast do issues get answered
is the backlog growing
are we keeping up with issues
project ki haalat kaisi hai
project kaisa chal raha hai
kya project theek hai
""",
    "ACTION_RECOMMENDATION": """
which of your proposals should i confirm
is there anything waiting for my decision
is there anything waiting for my sign off
what do i need to approve
what is waiting for my approval
which suggestions are pending
what did you suggest
show pending decisions
mujhe kya approve karna hai
""",
    "REPOSITORY_SEARCH": """
which file contains the retry logic
what does the search endpoint return
how do i run this on my laptop
has anybody asked for a csv export
how is a parcel stored
where does the label size come from
where is the timeout set
where is the database connection opened
where are sessions created
where do we parse the config file
where do we send the email
where does the app read its settings
where is this function used
which function sends the email
which file handles uploads
which class handles payments
which setting controls the port
how does the login check work
how does caching work
how does retry work
how are errors handled
how are files stored
how do i configure the timeout
how do i change the port
how do i install it
how do i run the tests
how can i use the client
what happens when the token expires
what happens when a request fails
what does the parse function do
what does this error mean
why does the import fail
is there an issue about dark mode
is there a ticket about search
is there support for windows
does it support unicode
did anyone mention path problems
did anyone ask about proxies
did someone complain about slow uploads
find the code for uploads
show me the code for login
search for timeout
login ka code kahan hai
upload kaise kaam karta hai
timeout kahan set hota hai
""",
}

# Words that point to a workflow whatever the rest of the sentence says. 2 is a strong hint, 1 a weak one.
CUES: dict[str, dict[int, str]] = {
    "REPOSITORY_OVERVIEW": {2: "purpose framework stack tour onboarding newcomer beginner introduce introduction cloned language languages", 1: "software project codebase explain describe tool built written solve feature audience samjhao batao kaam"},
    "ARCHITECTURE": {2: "cycle cyclic circular wired structure structured layout laid layer coupling coupled graph topology organized organised dhancha", 1: "component module service connect connected together depend import imports relate talk map core central flow"},
    "TOP_PRIORITIES": {2: "urgent urgently tackle focus pressing priority severe painful sabse pehle zaroori", 1: "first next now today important biggest worst serious attention matter soon todo start fire hurt wait hour plan critical backlog aaj karu bada"},
    "SECURITY_REVIEW": {2: "hack hacked hacker attack attacker exploit unsafe insecure cve breach breached injection leak leaked exposed secure compromised intruder malicious dangerous", 1: "safe secret token password permission private key risk data suraksha"},
    "RELEASE_ANALYSIS": {2: "ship shipping deploy deployment publish launch rollout rollback tagging production", 1: "version block stopping ready new upgrade update stable live last latest broke tag naya naye toota"},
    "DUPLICATE_ANALYSIS": {2: "repeated twice overlapping overlap identical alike copies copy same duplicate", 1: "similar again already before combine combined merged one group related issue report ticket reported ek jaise baar"},
    "NEEDS_INFORMATION": {2: "unclear vague clarify clarification unanswered thin reproduced reproduction incomplete adhura jankari", 1: "missing lack detail details reproduce step steps reporter reporters ask author facts issue report ticket kam"},
    "MAINTENANCE": {2: "refactor refactored refactoring cleanup clean messy debt legacy churn neglected deprecated fragile rot dead pin untested coverage saaf purana", 1: "old big long tests tested dependency dependencies library libraries package packages file files code improve documentation comments missing"},
    "MAINTAINER_BRIEF": {2: "digest recap standup yesterday lately recently happened miss missed hafte speed news hua badla", 1: "last few day days week month monday since update summary did done past changed status naya"},
    "PR_ANALYSIS": {2: "mergeable unmerged contributor contributors contribution contributions pr prs reviewer merge", 1: "merged review reviewed change changes open waiting ready risky"},
    "HEALTH_EXPLANATION": {2: "abandoned alive grade rate maintained haalat shape active", 1: "good well doing project repository quickly fast answered growing kaisa theek"},
    "ACTION_RECOMMENDATION": {2: "approve approval approving sign decision decisions suggested suggestions", 1: "pending waiting my need"},
    "REPOSITORY_SEARCH": {2: "implemented defined function class configure install kahan", 1: "where how code setting search find mention mentioned handled handle called uses option support kaise"},
}
