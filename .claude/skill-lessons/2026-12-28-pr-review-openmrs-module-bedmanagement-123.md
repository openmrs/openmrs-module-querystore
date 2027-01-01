# openmrs-module-bedmanagement #123 rounds 1-4 (heads 1d1a7362, 7851d158): when module advice is attached, and a stale package-info, never looked at

- PR https://github.com/openmrs/openmrs-module-bedmanagement/pull/123, both found in round 5 at head 01d74452 (the PR's own files are the same as at 7851d158). Posted as review 6523714219.
- Missed (1): the PR replaces a Spring-bean save handler with module `<advice>`. Core 2.7.x and 2.8.x start the scheduler before they attach module advice, at startup and at every module start or stop, so a scheduled task that calls `endVisit` in that moment ends the visit and leaves its bed occupied. On a released 2.8.8 server the head kept the bed and the base freed it.
- Missed (2): `api/.../aop/package-info.java`, unchanged, still says the package holds SaveHandlers and Validators, while the PR moves the bed release into an advice in that package.
- Seen or not: never noticed. The round record of rounds 1-4 names neither the scheduler, nor when advice is attached (round 3 read `ModuleFactory.loadAdvice` only for how it wraps an advice), nor package-info.
- Rule that should have caught them: Step 3's "Optional dependencies and lifecycle" (registration-order-sensitive code: beans, listeners, schedulers) for (1), and "Unchanged neighbors" for (2). Both existed; four rounds compared what the two mechanisms do on a save, and none compared when each one is active.
- Found by: (1) round 5's acceptance-criteria blind agent (bed123-r5-ac1), reproduced on real servers; (2) round 5's own pass.
- Also in round 5, caught before posting: the first draft said core 2.9.x is not affected, read off the startup order alone. The fix's blind refuter showed the same gap on a running 2.9.x server at a module start or stop, and that core already has a better place for the fix.
- Session 4c9f6dec-b214-4a3d-b129-5bcc38d6e90a.
