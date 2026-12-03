import sys


def apply_worker_limits(cpu_seconds: int, memory_mib: int):
    memory_bytes = memory_mib * 1024 * 1024
    if sys.platform == "win32":
        import pywintypes
        import win32api
        import win32job

        job = None
        try:
            job = win32job.CreateJobObject(None, "")
            limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
            basic = limits["BasicLimitInformation"]
            basic["LimitFlags"] |= (win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS
                                    | win32job.JOB_OBJECT_LIMIT_PROCESS_TIME
                                    | win32job.JOB_OBJECT_LIMIT_PROCESS_MEMORY)
            basic["ActiveProcessLimit"] = 1
            basic["PerProcessUserTimeLimit"] = cpu_seconds * 10_000_000
            limits["ProcessMemoryLimit"] = memory_bytes
            win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)
            win32job.AssignProcessToJobObject(job, win32api.GetCurrentProcess())
        except pywintypes.error:
            # Some hosts prohibit nested jobs. Parent-side teardown and deadlines still apply.
            if job is not None:
                job.Close()
            return None
        return job

    import resource

    for kind, cap in ((resource.RLIMIT_CORE, 0), (resource.RLIMIT_CPU, cpu_seconds),
                      (resource.RLIMIT_FSIZE, 0), (resource.RLIMIT_NOFILE, 256), (resource.RLIMIT_AS, memory_bytes)):
        _, hard = resource.getrlimit(kind)
        limit = cap if hard == resource.RLIM_INFINITY else min(cap, hard)
        resource.setrlimit(kind, (limit, limit))
    return None
