; Crynwr Ethernet packet-driver interface at INT 60h.
; The real-mode receiver never calls DOS, Blood or protected-mode code.
; One producer (the driver) publishes a frame by advancing the write slot.
; The foreground consumer only advances the read slot after copying.
cpu 386
bits 32
global packet_start, packet_stop, packet_write, packet_read

%define TX      256
%define FRAME   1536
%define RX      (TX+FRAME)
%define STRIDE  (FRAME+2)
%define SLOTS   8
%define PUT     240
%define TAKE    242
%define BUFSIZE (RX+SLOTS*STRIDE)

section .bss
segment16 resw 1
selector resw 1
handle resw 1
alignb 4
regs resb 52
%define di16 regs
%define si16 regs+4
%define bx16 regs+16
%define cx16 regs+24
%define ax16 regs+28
%define flags16 regs+32
%define es16 regs+34
%define ds16 regs+36

section .text
; Fill the DPMI real-mode register frame. ES=DS on entry from C.
prepare:
    mov edi, regs
    xor eax, eax
    mov ecx, 13
    rep stosd
    mov ax, [segment16]
    mov [es16], ax
    mov [ds16], ax
    mov ax, [handle]
    mov [bx16], ax
    ret

invoke:
    mov [ax16], ax
    mov edi, regs
    mov ebx, 60h
    xor ecx, ecx
    mov ax, 0300h
    int 31h
    jc .done
    bt word [flags16], 0
.done:
    ret

packet_start:
    push ebx
    push esi
    push edi
    ; Check the actual real-mode interrupt vector before invoking it.
    mov bl, 60h
    mov ax, 0200h
    int 31h
    jc .bad
    test cx, cx
    jz .bad
    movzx esi, dx
    cmp esi, 0fff5h
    ja .bad
    mov bx, cx
    mov ax, 0002h
    int 31h
    jc .bad
    push es
    mov es, ax
    cmp dword [es:esi+3], 'PKT '
    jne .absent
    cmp dword [es:esi+7], 'DRVR'
.absent:
    pop es
    jne .bad

    mov ebx, (BUFSIZE+15)/16
    mov ax, 0100h
    int 31h
    jc .bad
    mov [selector], dx
    mov [segment16], ax
    push es
    mov es, dx
    xor edi, edi
    mov esi, receiver
    mov ecx, receiver_end-receiver
    rep movsb
    mov dword [es:PUT], 0
    pop es
    call prepare
    mov word [bx16], 0ffffh   ; Ethernet DIX, any model, all protocols
    mov ax, 0201h
    call invoke
    jc .release
    mov ax, [ax16]
    mov [handle], ax
    call prepare
    mov word [di16], TX
    mov word [cx16], 6
    mov ax, 0600h             ; get_address
    call invoke
    jc .close
    mov edi, [esp+16]
    push ds
    mov ds, [selector]
    mov esi, TX
    mov ecx, 6
    rep movsb
    pop ds
    xor eax, eax
    jmp .return
.close:
    call packet_stop
    jmp .bad
.release:
    call release
.bad:
    mov eax, -1
.return:
    pop edi
    pop esi
    pop ebx
    ret

packet_stop:
    push ebx
    push edi
    call prepare
    mov ax, 0300h             ; release only our registration
    call invoke
    call release
    pop edi
    pop ebx
    ret
release:
    mov dx, [selector]
    mov ax, 0101h
    int 31h
    ret

packet_write:
    push ebx
    push esi
    push edi
    call prepare
    mov esi, [esp+16]
    mov ecx, [esp+20]
    cmp ecx, FRAME
    ja .bad
    mov [cx16], cx
    mov word [si16], TX
    mov edi, TX
    push es
    mov es, [selector]
    rep movsb
    pop es
    mov ax, 0400h
    call invoke
    sbb eax, eax
    jmp .done
.bad:
    mov eax, -1
.done:
    pop edi
    pop esi
    pop ebx
    ret

packet_read:
    push esi
    push edi
    mov edi, [esp+12]
    mov edx, [esp+16]
    push ds
    mov ds, [selector]
    xor eax, eax
    movzx ecx, word [TAKE]
    cmp cx, [PUT]
    je .done
    imul esi, ecx, STRIDE
    add esi, RX
    movzx ecx, word [esi]
    cmp ecx, edx
    ja .consume
    mov eax, ecx
    add esi, 2
    rep movsb
.consume:
    mov cx, [TAKE]
    inc cx
    and cx, SLOTS-1
    mov [TAKE], cx
.done:
    pop ds
    pop edi
    pop esi
    ret

; This position-independent fragment runs at segment16:0.
section .rodata
bits 16
receiver:
    test ax, ax
    jnz .publish
    cmp cx, FRAME
    ja .full
    mov di, [cs:PUT]
    inc di
    and di, SLOTS-1
    cmp di, [cs:TAKE]
    je .full
    push cs
    pop es
    imul di, [cs:PUT], STRIDE
    add di, RX
    mov [es:di], cx
    add di, 2
    retf
.full:
    xor di, di
    mov es, di
    retf
.publish:
    inc word [cs:PUT]
    and word [cs:PUT], SLOTS-1
    retf
receiver_end:
times (PUT - (receiver_end - receiver)) db 0
