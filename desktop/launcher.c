/* Native Windows entry point. No console, installer, admin rights or system Python. */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shlobj.h>
#include <shellapi.h>
#include <stdio.h>
#include <wchar.h>

#define CLASS_NAME L"PianoFlowPortableWindow"
#define OPEN_BUTTON 101
#define CLOSE_BUTTON 102
#define REOPEN (WM_APP + 1)
static HANDLE child, job;
static HWND status_label, open_button;
static wchar_t data_dir[32768], port_path[32768], stop_path[32768];
static unsigned int port;
static BOOL closing = FALSE;

static void open_browser(void) {
    if (!port || closing) return;
    wchar_t url[80];
    swprintf(url, 80, L"http://127.0.0.1:%u/", port);
    ShellExecuteW(NULL, L"open", url, NULL, NULL, SW_SHOWNORMAL);
}

static void request_stop(HWND hwnd) {
    if (closing) return;
    closing = TRUE;
    HANDLE f = CreateFileW(stop_path, GENERIC_WRITE, FILE_SHARE_READ, NULL,
                          CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f != INVALID_HANDLE_VALUE) CloseHandle(f);
    EnableWindow(open_button, FALSE);
    EnableWindow(GetDlgItem(hwnd, CLOSE_BUTTON), FALSE);
    SetWindowTextW(status_label, L"Cerrando PianoFlow...\nEsperando que terminen los procesos en curso.");
}

static LRESULT CALLBACK window_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_CREATE:
        status_label = CreateWindowW(L"STATIC", L"Iniciando PianoFlow...\nLa interfaz se abrirá en tu navegador.",
            WS_CHILD | WS_VISIBLE, 24, 24, 440, 64, hwnd, NULL, NULL, NULL);
        CreateWindowW(L"STATIC", L"Mantené esta ventana abierta mientras trabajás.",
            WS_CHILD | WS_VISIBLE, 24, 96, 440, 30, hwnd, NULL, NULL, NULL);
        open_button = CreateWindowW(L"BUTTON", L"Abrir PianoFlow", WS_CHILD | WS_VISIBLE | WS_TABSTOP,
            24, 145, 205, 36, hwnd, (HMENU)OPEN_BUTTON, NULL, NULL);
        CreateWindowW(L"BUTTON", L"Cerrar PianoFlow", WS_CHILD | WS_VISIBLE | WS_TABSTOP,
            245, 145, 205, 36, hwnd, (HMENU)CLOSE_BUTTON, NULL, NULL);
        EnableWindow(open_button, FALSE);
        SetTimer(hwnd, 1, 300, NULL);
        return 0;
    case WM_COMMAND:
        if (LOWORD(wp) == OPEN_BUTTON) open_browser();
        if (LOWORD(wp) == CLOSE_BUTTON) request_stop(hwnd);
        return 0;
    case REOPEN:
        ShowWindow(hwnd, SW_RESTORE);
        SetForegroundWindow(hwnd);
        open_browser();
        return 0;
    case WM_CLOSE:
        request_stop(hwnd);
        return 0;
    case WM_TIMER:
        if (child && WaitForSingleObject(child, 0) == WAIT_OBJECT_0) {
            DWORD code;
            GetExitCodeProcess(child, &code);
            if (code != 0) {
                wchar_t message[33000];
                swprintf(message, 33000, L"No se pudo ejecutar PianoFlow.\n\nExtraé el ZIP completo en una carpeta y volvé a intentarlo.\n\nRegistro para soporte:\n%ls\\pianoflow.log", data_dir);
                MessageBoxW(hwnd, message, L"PianoFlow", MB_ICONERROR);
            }
            DestroyWindow(hwnd);
            return 0;
        }
        if (!port && !closing) {
            FILE *f = _wfopen(port_path, L"r");
            unsigned int value = 0;
            if (f) { if (fscanf(f, "%u", &value) != 1) value = 0; fclose(f); }
            if (value > 0 && value <= 65535) {
                port = value;
                SetWindowTextW(status_label, L"PianoFlow está listo.\nPodés trabajar desde tu navegador.");
                EnableWindow(open_button, TRUE);
                open_browser();
            }
        }
        return 0;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR cmdline, int show) {
    (void)previous; (void)cmdline;
    HANDLE mutex = CreateMutexW(NULL, TRUE, L"Local\\PianoFlowPortable");
    if (!mutex) return 1;
    if (GetLastError() == ERROR_ALREADY_EXISTS) {
        HWND existing = FindWindowW(CLASS_NAME, NULL);
        if (existing) PostMessageW(existing, REOPEN, 0, 0);
        CloseHandle(mutex);
        return 0;
    }
    wchar_t root[32768], python[32768], command[65536], log_path[32768];
    DWORD n = GetModuleFileNameW(NULL, root, 32768);
    if (!n || n >= 32768) return 1;
    wchar_t *slash = wcsrchr(root, L'\\');
    if (!slash) return 1;
    *slash = 0;
    DWORD env_len = GetEnvironmentVariableW(L"PIANOFLOW_DESKTOP_DATA_DIR", data_dir, 32768);
    if (!env_len) {
        if (FAILED(SHGetFolderPathW(NULL, CSIDL_LOCAL_APPDATA, NULL, SHGFP_TYPE_CURRENT, data_dir))) return 1;
        wcscat(data_dir, L"\\PianoFlow");
    } else if (env_len >= 32768) return 1;
    if (SHCreateDirectoryExW(NULL, data_dir, NULL) != ERROR_SUCCESS && GetFileAttributesW(data_dir) == INVALID_FILE_ATTRIBUTES) {
        MessageBoxW(NULL, L"No se pudo crear la carpeta de datos de PianoFlow.", L"PianoFlow", MB_ICONERROR);
        return 1;
    }
    swprintf(port_path, 32768, L"%ls\\port.txt", data_dir);
    swprintf(stop_path, 32768, L"%ls\\stop", data_dir);
    swprintf(log_path, 32768, L"%ls\\pianoflow.log", data_dir);
    DeleteFileW(port_path);
    DeleteFileW(stop_path);
    swprintf(python, 32768, L"%ls\\runtime\\python.exe", root);
    swprintf(command, 65536, L"\"%ls\" -I -B -X utf8 -m app.desktop --data-dir \"%ls\"", python, data_dir);
    SECURITY_ATTRIBUTES sa = {sizeof(sa), NULL, TRUE};
    HANDLE log = CreateFileW(log_path, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                            &sa, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    HANDLE input = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                              &sa, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    STARTUPINFOW startup = {0};
    startup.cb = sizeof(startup);
    startup.dwFlags = STARTF_USESTDHANDLES;
    startup.hStdOutput = startup.hStdError = log;
    startup.hStdInput = input;
    PROCESS_INFORMATION process = {0};
    job = CreateJobObjectW(NULL, NULL);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits = {0};
    limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    if (!job || !SetInformationJobObject(job, JobObjectExtendedLimitInformation, &limits, sizeof(limits)) ||
        log == INVALID_HANDLE_VALUE || input == INVALID_HANDLE_VALUE ||
        !CreateProcessW(python, command, NULL, NULL, TRUE, CREATE_NO_WINDOW | CREATE_SUSPENDED,
                        NULL, root, &startup, &process)) {
        MessageBoxW(NULL, L"No se pudo iniciar PianoFlow.\nExtraé todo el ZIP antes de abrir PianoFlow.exe.", L"PianoFlow", MB_ICONERROR);
        return 1;
    }
    if (!AssignProcessToJobObject(job, process.hProcess)) {
        TerminateProcess(process.hProcess, 1);
        MessageBoxW(NULL, L"No se pudo iniciar el proceso local de PianoFlow.", L"PianoFlow", MB_ICONERROR);
        return 1;
    }
    ResumeThread(process.hThread);
    CloseHandle(process.hThread);
    CloseHandle(log);
    CloseHandle(input);
    child = process.hProcess;
    WNDCLASSW wc = {0};
    wc.lpfnWndProc = window_proc;
    wc.hInstance = instance;
    wc.hCursor = LoadCursor(NULL, IDC_ARROW);
    wc.hIcon = LoadIcon(NULL, IDI_APPLICATION);
    wc.hbrBackground = (HBRUSH)(COLOR_WINDOW + 1);
    wc.lpszClassName = CLASS_NAME;
    RegisterClassW(&wc);
    HWND hwnd = CreateWindowW(CLASS_NAME, L"PianoFlow", WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX,
        CW_USEDEFAULT, CW_USEDEFAULT, 500, 240, NULL, NULL, instance, NULL);
    if (!hwnd) return 1;
    ShowWindow(hwnd, show);
    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        if (!IsDialogMessageW(hwnd, &msg)) { TranslateMessage(&msg); DispatchMessageW(&msg); }
    }
    DWORD code = 1;
    GetExitCodeProcess(child, &code);
    CloseHandle(child);
    CloseHandle(job);
    ReleaseMutex(mutex);
    CloseHandle(mutex);
    return (int)code;
}
