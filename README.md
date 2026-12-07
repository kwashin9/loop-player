# Looping Audio Player  
## Getting It Running
- Install Git
```bash
sudo apt install git
```
- Clone the repository
```bash
git clone https://github.com/kwashin9/loop-player.git
```
- Install Python3 (May be already installed on your Linux distro)
```bash
sudo apt install python3
```
- Install Pip, Python Virtual Environment, and PortAudio
```bash
sudo apt install python3-pip python3-venv portaudio19-dev
```
- Create a virtual environment
```bash
python3 -m venv ~/.venv
```
- Activate the virtual environment
```bash
source ~/.venv/bin/activate
```
- Install sounddevice + NumPy + soundfile
```bash
pip install sounddevice numpy soundfile
```
  
Since sounddevice, NumPy, and soundfile were installed in the virtual environment, make sure the virtual environment is activated before running the audio player using `source path/to/venv/bin/activate` where `path/to/venv` is where the virtual environment was set up. If the command from the "Create a virtual environment" step was used, the path to the virtual environment is `~/.venv/`, in your home directory.  
The virtual environment can be deactivated by typing `deactivate` in the command line.

To run the audio player, type this in the command line:  
```bash
python3 ~/loop-player/loop_player.py <file> --start <time> --end <time>
```
`<file>` is the audio track you want to play, `--start <time>` is the start point of the loop, and `--end <time>` is the end point of the loop.

## Audio Player Commands  
While the audio player is running, commands can be executed from the command line. These commands are:
- `pause`: Pauses playback.
- `play`: Resumes playback.
- `next`: Stops the current track and starts playing the next track in the folder.
- `previous`: Stops the current track and starts playing the previous track in the folder.
	- The `next` and `previous` tracks inherit the currently playing track's loop points.
- `seek <time>`: Goes to the specified time in the track.
- `loop-start <time>`: Sets the start point of a loop for the current track.
- `loop-end <time>`: Sets the end point of a loop for the current track.

## Loop Point Saving  
Loop points are saved to a `loop_points.json` file in the same folder as the current track. Points are saved when:
- The audio player is launched with the `--start <time>` and `--end <time>` arguments.
- The loop points are changed using `loop-start <time>` and `loop-end <time>` commands.
- The next or previous track inherits an end point of the loop that is past the track's duration. The end point is changed to the very end of the track.

## Example of the loop_points.json file  
```json
{
  "/home/vboxuser/Music/legendary-air-ride-machine.wav": [
    5.376,
    94.65899999999999
  ],
  "/home/vboxuser/Music/battle-for-storm-hill.wav": [
    8.512,
    105.839
  ]
}
```
