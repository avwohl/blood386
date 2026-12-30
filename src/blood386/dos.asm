; Protected-mode DOS/32A entry and single-threaded Blood host services.
cpu 386
bits 32
section .data
program db 'PROGRAM.EXE', 0
trap_msg db 'Blood runtime trap', 13, 10
trap_len equ $ - trap_msg

section .bss
global dos_exit_hook
dos_exit_hook resd 1
; std.rt.arg_at reads a u64 per slot, including on 32-bit targets.
args resq 66
tail resb 128

section .text
extern main, dos_heap_end
global dos_start, dos_heap_pages, dos_no_grow, dos_trap
global __wasi_proc_exit, __wasi_fd_read, __wasi_fd_write
dos_start:
    cld
%ifdef FLAT
    ; uc386.dos_emu gives us argc in EAX and char **argv in EBX.
    cmp eax, 65
    ja dos_trap
    mov esi, ebx
    mov ebx, eax
    xor ecx, ecx
.arg:
    cmp ecx, ebx
    jae .run
    mov edx, [esi+ecx*4]
    mov [args+ecx*8], edx
    inc ecx
    jmp .arg
%else
    ; ES is the PSP selector on entry. DS is flat.
    movzx ecx, byte [es:80h]
    and ecx, 127
    mov esi, 81h
    mov edi, tail
    jecxz .copied
.copy:
    mov al, [es:esi]
    mov [edi], al
    inc esi
    inc edi
    loop .copy
.copied:
    push ds
    pop es
    mov byte [edi], 0
    mov esi, tail
    mov edi, tail
    mov dword [args], program
    mov ebx, 1
.skip:
    lodsb
    test al, al
    jz .run
    cmp al, ' '
    je .skip
    cmp al, 9
    je .skip
    mov [args+ebx*8], edi
    inc ebx
    xor edx, edx
.char:
    cmp al, '"'
    jne .plain
    xor dl, 1
    jmp .next
.plain:
    test dl, dl
    jnz .put
    cmp al, ' '
    je .end
    cmp al, 9
    je .end
.put:
    stosb
.next:
    lodsb
    test al, al
    jnz .char
    mov byte [edi], 0
    jmp .run
.end:
    xor eax, eax
    stosb
    jmp .skip
%endif
.run:
    mov dword [args+ebx*8], 0
    and esp, -16
    push dword 0
    push dword 0
    push dword args
    push ebx
    call main
    jmp terminate

__wasi_proc_exit:
    mov eax, [esp+4]
terminate:
    ; A resident packet driver must release its receiver before DOS reclaims it.
    cmp dword [dos_exit_hook], 0
    je .exit
    push eax
    call [dos_exit_hook]
    pop eax
.exit:
    mov ah, 4ch
    int 21h

dos_trap:
    mov ebx, 2
    mov ecx, trap_len
    mov edx, trap_msg
    mov ah, 40h
    int 21h
    mov eax, 101
    jmp terminate

; Pages below the end of the reserved heap are already committed.
dos_heap_pages:
    mov eax, dos_heap_end
    shr eax, 16
    ret
dos_no_grow:
    mov eax, -1
    ret

; Network byte order on an 80386. BSWAP requires a 486.
global dos_bswap32, dos_bswap64
dos_bswap32:
    mov eax, [esp+4]
    jmp swap_eax
dos_bswap64:
    mov edx, [esp+4]
    mov eax, [esp+8]
    xchg dl, dh
    rol edx, 16
    xchg dl, dh
swap_eax:
    xchg al, ah
    rol eax, 16
    xchg al, ah
    ret

; The Blood WASI runtime passes one iovec { pointer, length } per operation.
; A short transfer is legal. Never issue a zero-byte DOS write (truncate).
__wasi_fd_read:
    mov ah, 3fh
    jmp transfer
__wasi_fd_write:
    mov ah, 40h
transfer:
    push ebx
    mov ebx, [esp+8]
    mov edx, [esp+12]
    cmp dword [esp+16], 1
    jne .invalid
    mov ecx, [edx+4]
    mov edx, [edx]
    cmp ecx, 0x7fff
    jbe .check
    mov ecx, 0x7fff
.check:
    test ecx, ecx
    jz .done
    int 21h
    jc .err
    movzx ecx, ax
.done:
    mov edx, [esp+20]
    mov [edx], ecx
    xor eax, eax
    pop ebx
    ret
.err:
    cmp ax, 6
    mov eax, 8                     ; WASI EBADF
    je .return
    mov eax, 29                    ; WASI EIO
.return:
    pop ebx
    ret
.invalid:
    mov eax, 28                    ; WASI EINVAL
    jmp .return

; LLVM i386 compiler support. Shift the dividend left into EDI:ESI and
; replace each consumed bit with one bit of quotient. The result sign
; lives in the high bit of the mode word (bit 0 selects remainder).
global __udivdi3, __umoddi3, __divdi3, __moddi3
__udivdi3:
    xor ecx, ecx
    jmp divide
__umoddi3:
    mov ecx, 1
    jmp divide
__divdi3:
    mov ecx, 2
    jmp divide
__moddi3:
    mov ecx, 3
divide:
    push ebp
    push ebx
    push esi
    push edi
    mov eax, [esp+20]
    mov edx, [esp+24]
    mov ebx, [esp+28]
    mov ebp, [esp+32]
    mov esi, ebx
    or esi, ebp
    jz dos_trap
    test cl, 2
    jz .unsigned
    test edx, edx
    jns .positive
    neg eax
    adc edx, 0
    neg edx
    xor ecx, 80000000h
.positive:
    test ebp, ebp
    jns .unsigned
    neg ebx
    adc ebp, 0
    neg ebp
    test cl, 1
    jnz .unsigned
    xor ecx, 80000000h
.unsigned:
    push ecx
    mov ecx, 64
    xor esi, esi
    xor edi, edi
.step:
    shl eax, 1
    rcl edx, 1
    rcl esi, 1
    rcl edi, 1
    cmp edi, ebp
    jb .next
    ja .subtract
    cmp esi, ebx
    jb .next
.subtract:
    sub esi, ebx
    sbb edi, ebp
    inc eax
.next:
    loop .step
    pop ecx
    test cl, 1
    jz .sign
    mov eax, esi
    mov edx, edi
.sign:
    test ecx, ecx
    jns .done
    neg eax
    adc edx, 0
    neg edx
.done:
    pop edi
    pop esi
    pop ebx
    pop ebp
    ret

; File descriptors are DOS handles. Flags match the Blood runtime's WASI
; constants. No child processes inherit handles in this runtime.
global open, close, fstat
extern __errno_location
open:
    mov edx, [esp+4]
    mov eax, [esp+8]
    and eax, ~01000000h             ; O_CLOEXEC
    cmp eax, 2
    jbe .existing
    mov ecx, eax
    and ecx, ~3
    cmp ecx, 600h                  ; O_CREAT | O_TRUNC
    je .truncate
    cmp ecx, 0a00h                 ; O_CREAT | O_EXCL
    je .new
    cmp eax, 202h                  ; O_RDWR | O_CREAT
    jne unsupported
    mov ax, 3d02h
    clc
    int 21h
%ifdef FLAT
    cmp eax, -1
    je .truncate
    jmp .ok
%endif
    jnc .ok
    cmp ax, 2
    jne dos_error
.new:
%ifdef FLAT
    ; uc386 lacks 5Bh. Its virtual files belong to this single-threaded
    ; process, so nothing can race the attribute probe and create.
    mov ax, 4300h
    int 21h
    jnc .exists
    cmp ax, 2
    jne dos_error
    jmp .truncate
.exists:
    mov eax, 17                    ; EEXIST
    jmp set_errno
%else
    call create_new
    jc dos_error
    jmp .ok
%endif
.truncate:
    mov ah, 3ch
    xor ecx, ecx
    jmp .call
.existing:
    mov ah, 3dh
.call:
    clc
    int 21h
    jc dos_error
%ifdef FLAT
    ; uc386's legacy open/create API returns -1 instead of DOS CF:AX.
    cmp eax, -1
    je .missing
%endif
.ok:
    movzx eax, ax
    ret
%ifdef FLAT
.missing:
    mov eax, 2
    jmp set_errno
%endif

%ifndef FLAT
; DOS/32A's protected-mode 5Bh handler discards AX on success. Issue
; the same exclusive create through DPMI so DOS returns the file handle.
create_new:
    push ebx
    push esi
    push edi
    mov esi, edx
    mov edi, edx
    mov ecx, 256
    xor eax, eax
    repne scasb
    jne .fail
    sub edi, esi
    mov ecx, edi
    mov ebx, 16                    ; 256 bytes of conventional memory
    mov ax, 0100h
    int 31h
    jc .fail
    push edx                       ; allocation selector
    push es
    mov es, dx
    xor edi, edi
    rep movsb
    pop es
    sub esp, 52                    ; 50-byte real-mode call frame
    mov edi, esp
    mov edx, eax
    xor eax, eax
    mov ecx, 13
    rep stosd
    mov edi, esp
    mov word [edi+24h], dx         ; real-mode DS:DX = path segment:0
    mov word [edi+1ch], 5b00h
    mov ebx, 21h
    mov ax, 0300h
    int 31h
    setc bl
    mov edx, [esp+52]
    mov ax, 0101h
    int 31h
    movzx eax, word [esp+1ch]
    mov dx, [esp+20h]
    add esp, 56
    test bl, bl
    jnz .fail
    bt dx, 0                       ; propagate real-mode DOS carry
    jmp .return
.fail:
    mov eax, 1
    stc
.return:
    pop edi
    pop esi
    pop ebx
    ret
%endif

close:
    push ebx
    mov ebx, [esp+8]
    mov ah, 3eh
    int 21h
    pop ebx
    jc dos_error
    xor eax, eax
    ret

; Blood queries size for read_file preallocation. Supply the WASI
; regular-file fields, preserving the caller's position.
fstat:
    push ebx
    push edi
    push esi
    mov ebx, [esp+16]
    mov edi, [esp+20]
    mov ax, 4400h
    int 21h
    jc .error
    test dl, 80h
    jnz .device
    xor ecx, ecx
    xor edx, edx
    mov ax, 4201h
    int 21h
    jc .error
    movzx esi, ax
    shl edx, 16
    or esi, edx
    xor ecx, ecx
    xor edx, edx
    mov ax, 4202h
    int 21h
    jc .error
    movzx eax, ax
    shl edx, 16
    or eax, edx
    push eax
    mov ecx, esi
    shr ecx, 16
    movzx edx, si
    mov ax, 4200h
    int 21h
    pop esi
    jc .error
    mov edx, 81b6h                 ; S_IFREG | 0666
    jmp .fill
.device:
    xor esi, esi
    mov edx, 21b6h                 ; S_IFCHR | 0666
.fill:
    mov ecx, 36
    xor eax, eax
    rep stosd
    mov dword [edi-144+16], 1
    mov [edi-144+24], edx
    mov [edi-144+48], esi
    pop esi
    pop edi
    pop ebx
    ret
.error:
    pop esi
    pop edi
    pop ebx
dos_error:
    movzx edx, ax
    mov eax, 2                     ; ENOENT
    cmp edx, 2
    je set_errno
    cmp edx, 3
    je set_errno
    mov eax, 13                    ; EACCES
    cmp edx, 5
    je set_errno
    mov eax, 9                     ; EBADF
    cmp edx, 6
    je set_errno
    mov eax, 17                    ; EEXIST
    cmp edx, 80
    je set_errno
    mov eax, 5                     ; EIO
    jmp set_errno
unsupported:
    mov eax, 45                    ; ENOTSUP
set_errno:
    sub esp, 8
    push eax
    call __errno_location
    pop edx
    add esp, 8
    mov [eax], edx
    mov eax, -1
    ret

global memcpy, memmove, memset
memcpy:
memmove:
    push edi
    push esi
    mov edi, [esp+12]
    mov esi, [esp+16]
    mov ecx, [esp+20]
    mov eax, edi
    cmp edi, esi
    jbe .copy
    lea esi, [esi+ecx-1]
    lea edi, [edi+ecx-1]
    std
.copy:
    rep movsb
    cld
    pop esi
    pop edi
    ret

memset:
    push edi
    mov edi, [esp+8]
    mov eax, [esp+12]
    mov ecx, [esp+16]
    rep stosb
    mov eax, [esp+8]
    pop edi
    ret

; The WASI runtime has no-op printf stubs. Handle the formats emitted
; for failures and traps. Stream to the DOS handle without allocating.
global printf, dprintf
printf:
    mov eax, 1
    lea ecx, [esp+4]
    jmp format
dprintf:
    mov eax, [esp+4]
    lea ecx, [esp+8]
format:
    push ebp
    push ebx
    push esi
    push edi
    sub esp, 32
    mov ebx, eax
    mov esi, [ecx]
    lea edi, [ecx+4]
    xor ebp, ebp
.next:
    lodsb
    test al, al
    jz .done
    cmp al, '%'
    jne .char
    lodsb
    cmp al, 's'
    je .string
    cmp al, '.'
    je .span
    cmp al, 'd'
    je .integer
    cmp al, 'l'
    je .wide
.char:
    lea edx, [esi-1]
    mov ecx, 1
    jmp .emit
.string:
    mov edx, [edi]
    add edi, 4
    xor ecx, ecx
.scan:
    cmp byte [edx+ecx], 0
    je .emit
    inc ecx
    jmp .scan
.span:
    add esi, 2                     ; .*s
    mov ecx, [edi]
    mov edx, [edi+4]
    add edi, 8
    jmp .emit
.wide:
    add esi, 2                     ; llu
    mov eax, [edi]
    mov edx, [edi+4]
    add edi, 8
    mov byte [esp], 0
    jmp .number
.integer:
    mov eax, [edi]
    add edi, 4
    test eax, eax
    sets byte [esp]
    jns .positive
    neg eax
.positive:
    xor edx, edx
.number:
    push esi
    push edi
    lea esi, [esp+40]
    mov edi, 10
.digit:
    mov ecx, eax
    mov eax, edx
    xor edx, edx
    div edi
    xchg eax, ecx
    div edi
    add dl, '0'
    dec esi
    mov [esi], dl
    mov edx, ecx
    or ecx, eax
    jnz .digit
    cmp byte [esp+8], 0
    je .unsigned
    dec esi
    mov byte [esi], '-'
.unsigned:
    mov edx, esi
    pop edi
    pop esi
    lea ecx, [esp+32]
    sub ecx, edx
.emit:
    test ecx, ecx
    jz .next
    mov ah, 40h
    int 21h
    jc .fail
    movzx eax, ax
    add ebp, eax
    jmp .next
.fail:
    mov ebp, -1
.done:
    mov eax, ebp
    add esp, 32
    pop edi
    pop esi
    pop ebx
    pop ebp
    ret

; The i386 GNU ABI calls this hook for C++ constructors before main.
; Blood initializes its globals statically.
global __main, _alloca
__main:
    ret

; LLVM calls _alloca for large frames. DOS/32A commits our entire stack
; at load time, so there are no page faults to trigger. Reject a frame
; that would extend into the heap.
_alloca:
    push ecx
    lea ecx, [esp+8]
    sub ecx, eax
    jc dos_trap
    cmp ecx, dos_heap_end+32
    jb dos_trap
    xchg esp, ecx
    push dword [ecx+4]
    mov ecx, [ecx]
    ret

; Time services. DOS has no timezone database. Interpret its calendar as
; UTC. Its time-of-day clock reports hundredths but typically advances at
; about 18 Hz. The flat emulator instead supplies a synthetic BIOS tick.
section .data
month_start dw 0,31,59,90,120,151,181,212,243,273,304,334
section .bss
last_time resd 1
days resd 1
section .text
global __wasi_clock_time_get, usleep
__wasi_clock_time_get:
    mov eax, [esp+4]
    cmp eax, 1
    je .mono
    test eax, eax
    jnz .invalid
    push ebx
    push esi
    mov ah, 2ah
    int 21h
    movzx eax, cx
    ; In 1970..2099 every fourth year is a leap year.
    mov esi, eax
    sub eax, 1970
    imul eax, 365
    lea ebx, [esi-1969]
    shr ebx, 2
    add eax, ebx
    movzx ecx, dh
    movzx ebx, word [month_start+ecx*2-2]
    add eax, ebx
    movzx edx, dl
    lea ebx, [eax+edx-1]
    test esi, 3
    jnz .normal
    cmp ecx, 2
    jbe .normal
    inc ebx
.normal:
    imul ebx, 86400
    call dos_time
    xor edx, edx
    mov ecx, 100
    div ecx
    imul esi, edx, 10000000
    add eax, ebx
    mov ecx, 1000000000
    mul ecx
    add eax, esi
    adc edx, 0
    pop esi
    pop ebx
    jmp .store
.mono:
    call monotonic_ns
.store:
    mov ecx, [esp+16]
    mov [ecx], eax
    mov [ecx+4], edx
    xor eax, eax
    ret
.invalid:
    mov eax, 28
    ret

dos_time:
    mov ah, 2ch
    int 21h
    movzx eax, ch
    imul eax, 60
    movzx ecx, cl
    add eax, ecx
    imul eax, 60
    movzx ecx, dh
    add eax, ecx
    imul eax, 100
    movzx edx, dl
    add eax, edx
    ret

monotonic_ns:
%ifdef FLAT
    xor eax, eax
    int 1ah
    movzx eax, dx
    shl ecx, 16
    or eax, ecx
    mov ecx, 54925400
    mul ecx
%else
    call dos_time
    cmp eax, [last_time]
    jae .same_day
    inc dword [days]
.same_day:
    mov [last_time], eax
    mov ecx, 10000000
    mul ecx
    ; Add days * 86400000000000 nanoseconds.
    push ebx
    mov ebx, eax
    mov ecx, edx
    mov eax, (86400000000000 & 0ffffffffh)
    mul dword [days]
    add eax, ebx
    adc edx, ecx
    imul ecx, [days], (86400000000000 >> 32)
    add edx, ecx
    pop ebx
%endif
    ret

; Blood bounds a single usleep to 500000 microseconds. Poll with one
; extra tick of margin so a call across a tick boundary still waits.
usleep:
    push ebx
    push esi
    mov eax, [esp+12]
    test eax, eax
    jle .done
    imul ebx, eax, 1000
    add ebx, 55000000
    call monotonic_ns
    mov esi, eax
.wait:
    call monotonic_ns
    sub eax, esi
    cmp eax, ebx
    jb .wait
.done:
    xor eax, eax
    pop esi
    pop ebx
    ret
