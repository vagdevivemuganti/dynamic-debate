from flask import Flask, render_template, make_response
from flask_socketio import SocketIO, join_room, emit
import ollama, threading, time

app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0
socketio = SocketIO(app, cors_allowed_origins="*")

rooms = {}

@app.after_request
def add_header(response):
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/debate")
def debate():
    return render_template("debate.html")


@socketio.on("join")
def join(data):
    room=data.get("room")
    name=data.get("name")
    team=data.get("team")
    topic=data.get("topic")
    limit=int(data.get("limit"))
    minutes=int(data.get("minutes"))

    join_room(room)

    if room not in rooms:
        rooms[room]={
            "topic":topic,
            "limit":limit,
            "minutes":minutes,
            "A":[],  # Team A messages
            "B":[],  # Team B messages
            "usersA":[],
            "usersB":[],
            "started":False
        }

    if team=="A":
        if len(rooms[room]["usersA"])>=limit:
            emit("full","Team A is full!",room=room)
            return
        rooms[room]["usersA"].append(name)

    else:
        if len(rooms[room]["usersB"])>=limit:
            emit("full","Team B is full!",room=room)
            return
        rooms[room]["usersB"].append(name)

    emit("system",f"{name} joined Team {team}",room=room)

    # START WHEN FULL
    if (len(rooms[room]["usersA"])==limit and
        len(rooms[room]["usersB"])==limit and
        not rooms[room]["started"]):

        rooms[room]["started"]=True
        emit("start","Debate Started!",room=room)

        threading.Thread(target=timer,args=(room,)).start()


@socketio.on("chat")
def chat(data):
    room=data.get("room")
    name=data.get("name")
    team=data.get("team")
    msg=data.get("msg")

    if not rooms.get(room,{}).get("started"):
        emit("system","Debate not started yet",room=room)
        return

    text=f"{name} (Team {team}): {msg}"
    rooms[room][team].append(text)
    emit("msg",{"team":team,"text":text},room=room)


def timer(room):
    total=rooms[room]["minutes"]*60
    while total>0:
        socketio.emit("timer",total,room=room)
        time.sleep(1)
        total-=1
    judge(room)


def judge(room):
    topic=rooms[room]["topic"]
    teamA="\n".join(rooms[room]["A"])
    teamB="\n".join(rooms[room]["B"])

    prompt=f"""
Topic: {topic}

Team A:
{teamA}

Team B:
{teamB}

Say:
Winner: Team A or Team B
Reason: short
"""

    res=ollama.chat(model="mistral",
                    messages=[{"role":"user","content":prompt}])

    socketio.emit("result",res["message"]["content"],room=room)


if __name__=="__main__":
   socketio.run(app, host="127.0.0.1", port=5055)