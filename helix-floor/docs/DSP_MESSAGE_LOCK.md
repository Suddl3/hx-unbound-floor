# One message at a time to each DSP

In every builder mix (`NAM_MSG_LOCK=1`, `floor/stage_msg_lock.py`). `NAM_MSG_LOCK=0 build_floor2.py --mix ...` builds a mix without it.

## The fault

**A setting changed in the first seconds after a start could leave a path silent until the next start.**

- A message to a DSP is several writes to the link: a header of 8 bytes, the body, and for a stream its data in pieces of 512 bytes. The link has a lock
  for one write, but nothing keeps another task's message out from between two of them [code].
- After every start the NAM store sends each stored A2 Lite capture to both DSPs (`m4/nam_afb.s`): 8 KB in one message, one at most every 10 ms.
  NAM Full's table is 54 KB in one message, 42 to 56 ms.
- The feed holds the firmware's core lock while it sends. A settings write does not take that one, so its words could land inside a capture's message. The DSP
  then takes them for capture data, and the capture's last words for commands.
- Stock has the same gap, but sends nothing large once the preset has loaded. A mix without the store (SPMNLV) has no feed either; the fault is not expected there, and not tried.

## The fix

One lock for each DSP, held for a whole message.

| What | Where |
|---|---|
| Every sender goes through one table of 28 functions. Its address is in one place, the literal at `0x1000f164` | now `0x2807b0e8`, a copy of the table |
| 26 of them send. Each has a front: take the DSP's lock, call the stock function, give the lock back | `0x2807b000`, 232 bytes |
| The two locks: stock's own mutex, zeros in the image | `0x2807b158` |
| The captures' feed calls message 0x11's function by its address: two words in AFB, one or more in the feed host | they name that function's front |

- **Two entries stay stock's.** `+0x38` waits for a message *from* the DSP: with a lock there nothing could be sent any more. `+0x54` is the link's hold switch, no
  message.
- While a task holds the lock it takes only the link's own lock and, for a stream, what its source needs. No way was found on which a task holds the
  memory card's lock and sends to a DSP, so the locks can't wait for each other in a circle [code].
- A message to one DSP does not hold up the other one.
- The code lies in the unused copy of the DSP program (segment 2). Entry 0 keeps its size, no DSP memory is used, and every place must hold the
  stock bytes, or the build stops. Each sender needs 24 bytes more of its task's stack.

## Tested on a Floor

2027-01-02. After each start Headphones Monitor was written twice over USB as soon as the Floor was back, then both paths were measured with a tone:

| Build | Starts with a silent path |
|---|---|
| Stock 3.80.0 | 0 of 6 |
| `main` d9c0908d + the USB fix (mix SMNLFIV) | 5 of 5 |
| The same + the message lock | **0 of 10** |

**The freeze, Line 6's own:** a setting changed over USB soon after a start can stop the Floor's main program until it is switched off. Up to 150 changes of Headphones
Monitor a run, each run about a minute after a start:

| Build | Runs that froze |
|---|---|
| Stock 3.80.0 | 4 of 10 |
| `main` d9c0908d + the USB fix | 6 of 10 |
| The same + the message lock | **0 of 10** |

So the freeze very likely comes from mixed messages too. The lock on stock alone has not been tried.

Also with the lock: NAM Full and NAM A2 Lite by sound as before, the presets unchanged, no click in 20 one-minute playback runs with an editor session.

`main`'s build without that write: 0 of 8. Ten minutes after a start: 0 of 1. The build with the lock also has the USB fix; this branch's own build has not been on a Floor.

## In an emulator

`tests/test_msg_lock.py` runs stock's own link code and mutex with two and three tasks (`HX_FLOOR_HXF` = the stock file; needs `unicorn`). The link and the task
switch are stand-ins: another task runs after every write.

| | Stock | With the lock |
|---|---|---|
| A capture's message and one of the 26 others at the same DSP, each mixed or not | 52 of 52 mixed | 0 |
| Started the other way round | 50 of 52 mixed | 0 |
| The bytes sent, the return value and the caller's registers, each function alone | | the same |
| A sender while another task waits for a message from the DSP | | gets through |
