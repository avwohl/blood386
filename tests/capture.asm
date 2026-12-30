; Launch a DOS executable with the current command tail and capture stderr.
; FreeCOM does not provide portable 2> redirection.
bits 16
org 100h
    mov sp, top
    mov bx, (top - $$ + 100h + 15) / 16
    mov ah, 4ah
    int 21h
    jc fail
    mov dx, error_file
    xor cx, cx
    mov ah, 3ch
    int 21h
    jc fail
    mov bx, ax
    mov cx, 2
    mov ah, 46h
    int 21h
    jc fail
    mov ah, 3eh
    int 21h
    mov [params+4], ds
    mov [params+8], ds
    mov [params+12], ds
    mov dx, exe
    mov bx, params
    mov ax, 4b00h
    int 21h
    jc fail
    mov ah, 4dh
    int 21h
    mov ah, 4ch
    int 21h
fail:
    mov ax, 4cfeh
    int 21h
params dw 0, 80h, 0, 5ch, 0, 6ch, 0
%ifndef PROGRAM
%define PROGRAM 'NETTEST.EXE'
%endif
exe db PROGRAM, 0
error_file db 'ERR.TXT', 0
times 512 db 0
top:
