aup2flacs
=========

Project converts an AUP3 file corresponding to a published album to a folder of FLACs.

Script `aup2flac.zsh` takes arguments for artist and album such that 

    ./scripts/aup2flac.zsh "{artist}" "{album}"

produces from

    ./recordings/{artist}/{album}.aup3

files

    ./music/{artist}/{album}/{trackname}.flac

with intermediate artefacts saved as siblings of the source AUP3. 
