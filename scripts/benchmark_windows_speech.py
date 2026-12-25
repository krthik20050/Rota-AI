"""Offline SAPI to faster-whisper accuracy and decode timing. Pass a local model directory."""

import argparse
import json
import re
import tempfile
import time
from pathlib import Path

import numpy as np

PHRASES = """Open the gate.
Where are my glasses?
Please call me later.
Cancel the order.
What time is it?
Close the curtains.
The printer is offline.
Turn down the volume.
Have a lovely evening.
Save a copy.
Asha booked a flight to Chennai.
Did Rahul receive the invoice?
Kochi gets heavy rain in June.
Meera left for Bangalore yesterday.
Arjun works with the design team.
Priya is presenting in Mumbai.
Please send the notes to Kavya.
Ananya joined the morning session.
How far is Delhi from Jaipur?
Kiran ordered tea without sugar.
Bring rice, milk, and apples.
Pack a torch, batteries, and socks.
Add pens, notebooks, and envelopes to the list.
We need three things for my sister, a scarf, a book, and a watch.
The colours are green, yellow, and blue.
First wash the carrots, second chop them, third heat the oil.
Collect the keys, the receipt, and the map.
My shopping list includes tomatoes, onions, and beans.
Please buy some butter, bread, and cheese.
Take the stairs, turn left, and wait outside.
Move the call to Friday, sorry, Monday.
The file is on the desk, actually on the shelf.
I think we should, um, take a break.
Send two copies, no, make that four.
I mean the second draft, not the original.
Wait a minute, let me check again.
She said yes, then changed her mind.
It was raining, well, just drizzling.
We should probably, you know, try again.
Reserve a room for tonight instead of tomorrow.
Update the Python dependencies before deployment.
Open a pull request on GitHub.
The database connection timed out.
Restart the server after the migration.
Use a smaller batch size for inference.
Why is the microphone muted?
The browser extension needs permission.
Check the logs for network errors.
Run the unit tests before merging.
Verify the checksum of the installer.
The appointment starts at half past nine.
Our budget is five thousand rupees.
The package weighs three kilograms.
Meet me at platform seven.
The train leaves in twenty minutes.
We need a dozen blue folders.
Please count backwards from ten.
Take the second exit at the roundabout.
The temperature fell by six degrees.
The contract expires next April.
Dear team, thank you for the quick response.
Could you share the revised proposal by tomorrow afternoon?
I have attached the signed agreement for your records.
We look forward to welcoming you to our office.
Please confirm whether the shipment has arrived.
Let me know if you have any questions about the schedule.
I appreciate the effort everyone put into this project.
Would it be possible to extend the deadline?
The meeting has been moved to the smaller conference room.
Thanks again for taking the time to review our application.
Is the new menu available on weekends?
Who left a bicycle outside the library?
Can you hear the birds in the garden?
How do I change the delivery address?
When does the last ferry leave the harbour?
Which entrance should visitors use?
Why did the lights go out during rehearsal?
Could we stop for coffee on the way home?
Does the museum accept student passes?
Will the bakery be open on Sunday?
The first prototype worked well. The next one needs a stronger frame.
We finished the report early. Please double check the totals before sending it.
The roads are flooded. Take the longer route through the hills.
The parcel arrived this morning. One corner of the box was damaged.
I have reviewed your changes. Everything looks good except the navigation bar.
The client liked the presentation. They asked for a shorter version for investors.
Our flight was delayed. We still reached the hotel before dinner.
The workshop is full. Add your name to the waiting list.
There is a spare key under the flower pot. Remember to lock the back door.
I will be away next week. Contact the support team for urgent requests.
Fresh flowers filled the front room with a sweet scent.
A quiet crowd watched the final match from the balcony.
Several small ships sailed past the old lighthouse.
The children chose chocolate cake for the celebration.
We walked through the narrow streets until we found the station.
A bright orange kite floated above the cricket ground.
Paint the wooden bench before the rainy season begins.
The orchestra played softly while the audience settled down.
Check the weather forecast before you leave for the mountains.
Please remember to return the borrowed equipment after the event.""".splitlines()


def distance(reference, output):
    row = list(range(len(output) + 1))
    for i, word in enumerate(reference, 1):
        prev, row = row, [i]
        for j, token in enumerate(output, 1):
            row.append(min(prev[j] + 1, row[-1] + 1, prev[j - 1] + (word != token)))
    return row[-1]


def main():
    import win32com.client as com
    from faster_whisper import WhisperModel

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    assert len(set(PHRASES)) == len(PHRASES) == 100
    model = WhisperModel(
        str(args.model.resolve(strict=True)),
        device="cpu",
        compute_type="int8",
        cpu_threads=4,
        local_files_only=True,
    )
    voice = com.Dispatch("SAPI.SpVoice")
    voices = voice.GetVoices()
    errors = words = 0
    times = []
    with tempfile.TemporaryDirectory() as folder:
        for i, text in enumerate(PHRASES):
            path = str(Path(folder) / f"{i}.wav")
            voice.Voice = voices.Item(i % voices.Count)
            voice.Rate = (i % 3) - 1
            stream = com.Dispatch("SAPI.SpFileStream")
            stream.Open(path, 3)
            try:
                voice.AudioOutputStream = stream
                voice.Speak(text)
            finally:
                stream.Close()
            start = time.perf_counter()
            segments, _ = model.transcribe(
                path,
                language="en",
                beam_size=1,
                best_of=1,
                temperature=0,
                condition_on_previous_text=False,
            )
            output = " ".join(s.text.strip() for s in segments)
            times.append(round((time.perf_counter() - start) * 1000))
            ref, hyp = [re.findall(r"\w+", s.casefold()) for s in (text, output)]
            n = distance(ref, hyp)
            words += len(ref)
            errors += n
            print(
                json.dumps(dict(reference=text, output=output, errors=n, decode_ms=times[-1])),
                flush=True,
            )
    print(
        json.dumps(
            dict(
                samples=len(times),
                words=words,
                errors=errors,
                wer=errors / words,
                p50_ms=np.median(times),
                p95_ms=np.percentile(times, 95),
            )
        )
    )


if __name__ == "__main__":
    main()
