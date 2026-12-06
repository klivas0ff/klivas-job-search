import re


_GIVEN = {
    "aarti", "aarav", "aanya", "abdul", "abdullah", "abhay", "abhinav", "abhishek", "adarsh", "aditi", "aditya", "ajay", "ajit",
    "akanksha", "akash", "akriti", "akshat", "akter", "alok", "amit", "amrita", "anam", "ananya", "anil", "aniket", "anirudh",
    "anisha", "anitha", "anjali", "ankit", "ankur", "anup", "anupam", "anusha", "aparna", "aravind", "arbaaz",
    "arjun", "arpita", "arun", "ashok", "ashwin", "ashwini", "banu", "beemari", "bharat", "bhaskar", "bhavik", "bhavika", "bhavna", "bhavya",
    "blesso", "chandan", "chandni", "chetan", "chitra", "dagdu", "darshan", "deepa", "deepak", "deepali", "deepika", "devanshu",
    "devesh", "dhruv", "dilip", "dinesh", "disha", "divya", "diya", "farjana", "ganesh", "gaurav", "gautam", "girish", "gopal",
    "govind", "hardik", "harish", "harpreet", "harshit", "harshita", "hema", "hemal", "indira", "ishita",
    "jabez", "jagdish", "jagriti", "jaya", "jayant", "jhansi", "jyoti", "kailash", "kalpana", "kalyan", "kamal", "kanika", "kartik", "karthik",
    "karthikeyan", "kaushik", "kavita", "keerthi", "khaja", "kiran", "kishore", "komal", "kompala", "krishna", "kunal",
    "laiba", "lakshmi", "lalit", "latika", "lavanya", "laxmi", "lokesh", "madhav", "madhavi", "madhuri", "mahesh", "manish",
    "manisha", "manoj", "manoy", "mayank", "meenakshi", "mehul", "milind", "mohan", "mohit", "murtaza",
    "navitha", "priti", "dasari", "sangwan", "romadhon", "reshma",
    "mukesh", "murali", "nagendra", "namrata", "nandini", "naren", "naresh", "naveen", "neelam",
    "neha", "nikhil", "nikhita", "nilesh", "nirmal", "nisha", "nishant", "nitu", "omkar", "padma", "padmaja",
    "pallavi", "pankaj", "parth", "parul", "piyush", "poonam", "pooja", "pradeep", "pranav",
    "prashant", "pratik", "pratyusha", "praveen", "preeti", "prity", "priya", "priyanka", "priyanshi", "raghav", "raghu", "raghunath", "rahul",
    "rajeev", "rajesh", "rajiv", "rajkumar", "rajni", "rakesh", "raman", "ramesh", "ramya", "ranjit", "ranjith",
    "rashmi", "ravi", "ravindra", "reethu", "rekha", "renu", "reshma", "richa", "rishitha", "ritesh", "rohan", "rohit", "rohith",
    "abirami", "abubacker", "akhil", "ayesha", "bharathi", "daman", "dhruval", "falak", "gunjan", "kavya", "kowshick", "nischal", "ruchika", "sachin", "sanjana", "sathwik", "shekhar", "sivabharathi",
    "sagar", "sai", "saira", "sakshi", "sameer", "sandeep", "sangeetha", "sanjana", "sanjay", "satish", "saurabh", "shireesha", "swarnali", "tanisha", "trisha",
    "shalini", "shankar", "shashank", "shilpa", "shivam", "shobha", "shreya", "shruti", "shweta",
    "siddharth", "siddhartha", "simran", "sneha", "snehal", "sonali", "sourabh", "sravan", "sreedevi",
    "sridhar", "srinivas", "sriram", "subhash", "sudhir", "suman", "sumit", "sunil", "sunita",
    "suraj", "suresh", "sushma", "swati", "swathi", "tanuja", "tanvi", "tarun", "tejas", "trupti",
    "umesh", "usman", "vaishali", "vandana", "varsha", "varun", "venkat", "venkata", "venkatesh", "vibhuti",
    "vidya", "vignesh", "vijay", "vikas", "vikram", "vikrant", "vinay", "vinod", "vishal", "vishnu", "vivek",
    "yamika", "yash", "yogesh",
    "дипали", "манодж", "рахул", "прия", "амит", "анкит", "суреш", "раджеш", "санжей", "санджай",
    "пуджа", "анджали", "рави", "арун", "сандип", "динеш", "ашок", "анил", "сунил", "кархик",
    "арджун", "рохит", "нихил", "акаш", "вивек", "маниш", "нитин", "сачин", "гаурав", "дипак",
    "дипика", "панкaj", "пранав", "рохан", "симран", "решма", "апарна", "неха", "вишал", "йогеш",
}

_SURNAME = {
    "agarwal", "aggarwal", "agrawal", "ahuja", "arora", "bajaj", "bajpai", "banerjee", "bansal",
    "bedi", "bhandari", "bhasin", "bhatia", "bhattacharya", "bhattacharyya", "bhatt", "bhosale",
    "bindal", "biswas", "chakraborty", "chakrabarti", "chamoli", "chatterjee", "chaudhary",
    "choudhary", "choudhury", "chowdhury", "chopra", "desai", "deshmukh", "deshpande", "dhillon",
    "dounjeghar", "dubey", "dutta", "gaikwad", "garg", "ghosh", "gokhale", "goyal", "gupta",
    "hegde", "iyengar", "iyer", "jadhav", "jain", "jha", "joshi", "kaur", "kamath", "kapoor",
    "kataria", "khanna", "kulkarni", "kumar", "malhotra", "mandloi", "mathur", "mehta", "mehra",
    "menon", "mishra", "mittal", "mukherjee", "naidu", "naik", "nair", "nambiar", "oberoi",
    "ajmal", "akter", "baghel", "bakshi", "balla", "baranwal", "chambyal", "gummadi", "gunathilaka", "kedare", "madishetty", "merchant", "negi", "pandey", "pandya", "patel", "perera", "putha", "rasheed", "raut", "sarbadhikary", "sekar", "siddi", "tomar", "virani", "warude",
    "patil", "pillai", "prasad", "puri", "ramanathan", "randhawa", "rao", "reddy", "sandhu",
    "saxena", "sen", "sethi", "shaik", "sharma", "shetty", "shinde", "shukla", "sidhu", "singh", "singhal", "soni",
    "sinha", "srivastava", "subramanian", "surender", "thakur", "tiwari", "tripathi", "trivedi",
    "tyagi", "upadhyay", "verma", "yadav",
    "сингх", "шарм", "шарма", "пател", "гупта", "кумар", "редди",
}

_AMBIGUOUS = {
    "anand", "bose", "das", "dave", "devi", "gill", "kar", "modi", "pal", "roy", "shah", "sunny",
}


def _tokens(name):
    return [token.lower() for token in re.findall(r"[A-Za-zА-Яа-яЁё]+", name or "")]


def indian_author(name):
    tokens = _tokens(name)
    if not tokens:
        return False
    strong = [token for token in tokens if token in _GIVEN or token in _SURNAME]
    if strong:
        return True
    ambiguous = [token for token in tokens if token in _AMBIGUOUS]
    return len(ambiguous) >= 2 or (len(ambiguous) == 1 and len(tokens) == 1)


def check():
    failed = []
    cases = (
        (True, "Sachin Kedare"),
        (True, "Abirami Ramanathan"),
        (True, "Tanisha H."),
        (True, "Kavya Roy"),
        (True, "Dia Sen"),
        (True, "Trisha Bakshi"),
        (True, "Gunjan Baranwal"),
        (True, "Deepali Singh"),
        (True, "Manoj Kumar"),
        (True, "Manoy Sharma"),
        (True, "Rahul kumar"),
        (True, "Simran Kaur Randhawa"),
        (True, "Vibhuti Gupta"),
        (True, "Aparna Sreedevi"),
        (True, "Sunny Choudhary"),
        (True, "Reshma P"),
        (True, "Akshat Mandloi"),
        (True, "Reethu Surender"),
        (True, "Shekhar Tyagi"),
        (True, "Dhruval M Soni"),
        (True, "Kowshick Putha"),
        (True, "Sathwik Madishetty"),
        (True, "Krips Virani"),
        (True, "Jhansi P"),
        (True, "Rabbi Shaik"),
        (True, ".. Ranjith"),
        (True, "Bhavik Pandya"),
        (True, "Priyanshi Baghel"),
        (True, "Beemari Rishitha siddi"),
        (True, "Abdul Fathir Ramadhan"),
        (True, "Abdullah Algamal"),
        (True, "Anil Negi"),
        (True, "Harshita Tomar (She/her)"),
        (True, "Sangeetha Sekar"),
        (True, "Farjana Akter Papri"),
        (True, "swarnali sarbadhikary"),
        (False, "Jay Lee"),
        (False, "Cristina Voicu"),
        (False, "Vesela Doychinova"),
        (False, "Daniel Krasilnikov"),
        (False, "Tatyana Velikanova"),
        (False, "Elina Reviakina"),
        (False, "Tamer Omar"),
        (False, "Penny Spanbauer"),
        (False, "Nataliia Bohdanova"),
        (False, "Elias Pardo"),
        (False, "Al Geemi Contracting Co. L.L.C"),
        (False, "XIAOXI TECH MALAYSIA SDN BHD"),
        (False, "Institute of Foundation Models"),
        (False, "UKRINFOSYSTEMS"),
    )
    for expected, name in cases:
        got = indian_author(name)
        if got != expected:
            failed.append({"name": name, "expected": expected, "got": got})
    return failed
