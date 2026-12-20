
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Lock,
  Mail,
  ShieldCheck,
  User,
  UserPlus,
  GraduationCap,
  Eye,
  EyeOff,
  BookOpen,
  Hash,
  CheckCircle2,
  AlertCircle,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

type Mode = 'login' | 'signup';
type UserRole = 'student' | 'examiner';

export const LoginPage: React.FC = () => {
  const { login, registerStudent, logout } = useAuth();
  const navigate = useNavigate();

  const [mode, setMode] = useState<Mode>('login');
  const [role, setRole] = useState<UserRole>('student');

  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');

  const [fullName, setFullName] = useState('');
  const [username, setUsername] = useState('');
  const [rollNumber, setRollNumber] = useState('');
  const [degree, setDegree] = useState('');
  const [department, setDepartment] = useState('');
  const [semester, setSemester] = useState('');
  const [email, setEmail] = useState('');

  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [loading, setLoading] = useState(false);

  const redirectByRole = (userRole: string) => {
    if (userRole === 'student') {
      navigate('/student');
      return;
    }

    if (userRole === 'examiner') {
      navigate('/examiner');
      return;
    }

    throw new Error('Your account does not have a valid role.');
  };

  const validatePassword = (value: string) => {
    if (value.length < 8) {
      return 'Password must contain at least 8 characters.';
    }

    if (!/[A-Z]/.test(value)) {
      return 'Password must contain at least one uppercase letter.';
    }

    if (!/[a-z]/.test(value)) {
      return 'Password must contain at least one lowercase letter.';
    }

    if (!/[0-9]/.test(value)) {
      return 'Password must contain at least one number.';
    }

    if (!/[@#$%&*!_]/.test(value)) {
      return 'Password must contain at least one special character (@#$%&*!_).';
    }

    return '';
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    setError('');
    setSuccess('');
    setLoading(true);

    try {
      if (mode === 'login') {
        if (!identifier.trim() || !password) {
          throw new Error('Please enter your Email ID or Username and Password.');
        }

        const user = await login(identifier.trim(), password);

        if (user.role !== role) {
          await logout();
          throw new Error(
            `This account is not registered as an ${role === 'student' ? 'Student' : 'Examiner'} account. Please select the correct account type.`
          );
        }

        redirectByRole(user.role);
        return;
      }

      if (
        !fullName.trim() ||
        !username.trim() ||
        !rollNumber.trim() ||
        !degree.trim() ||
        !department.trim() ||
        !semester.trim() ||
        !email.trim() ||
        !password ||
        !confirmPassword
      ) {
        throw new Error('Please fill in all the fields.');
      }

      const passwordError = validatePassword(password);

      if (passwordError) {
        throw new Error(passwordError);
      }

      if (password !== confirmPassword) {
        throw new Error('Password and Confirm Password do not match.');
      }

      await registerStudent({
        email: email.trim(),
        username: username.trim(),
        full_name: fullName.trim(),
        password,
        roll_number: rollNumber.trim(),
        degree: degree.trim(),
        department: department.trim(),
        semester: semester.trim(),
      });

      setIdentifier(email.trim());
      setPassword('');
      setConfirmPassword('');
      setRole('student');
      setMode('login');
      setSuccess(
        'Account created successfully! Please Sign In using your Email ID or Username and Password.'
      );
    } catch (err: unknown) {
      const message =
        err instanceof Error
          ? err.message
          : 'Something went wrong. Please try again.';

      setError(message);
    } finally {
      setLoading(false);
    }
  };

  const switchMode = (newMode: Mode) => {
    setMode(newMode);
    setError('');
    setSuccess('');
    setPassword('');
    setConfirmPassword('');

    if (newMode === 'signup') {
      setRole('student');
    }
  };

  const inputClass =
    'w-full rounded-xl border border-slate-300 bg-white px-4 py-3 pl-11 text-sm text-slate-800 outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100';

  const labelClass =
    'mb-2 block text-sm font-semibold text-slate-700';

  return (
    <div className="min-h-screen bg-slate-100">
      <div className="grid min-h-screen lg:grid-cols-2">

        {/* LEFT SIDE */}
        <div className="relative hidden overflow-hidden bg-gradient-to-br from-indigo-950 via-indigo-900 to-slate-950 p-12 text-white lg:flex lg:flex-col lg:justify-between">
          <div className="absolute -right-32 -top-32 h-96 w-96 rounded-full bg-indigo-500 opacity-20 blur-3xl" />
          <div className="absolute -bottom-32 -left-32 h-96 w-96 rounded-full bg-blue-500 opacity-20 blur-3xl" />

          <div className="relative z-10">
            <div className="flex items-center gap-3">
              <div className="rounded-xl bg-white/10 p-3">
                <ShieldCheck size={30} />
              </div>
              <div>
                <h1 className="text-2xl font-bold">VivaGuard AI</h1>
                <p className="text-sm text-indigo-200">
                  Intelligent Viva Proctoring System
                </p>
              </div>
            </div>
          </div>

          <div className="relative z-10 max-w-lg">
            <p className="mb-4 text-sm font-semibold uppercase tracking-[0.2em] text-indigo-300">
              Secure Examination Platform
            </p>

            <h2 className="mb-6 text-4xl font-bold leading-tight">
              Smart Monitoring.
              <br />
              Secure Viva.
              <br />
              Fair Assessment.
            </h2>

            <p className="mb-10 text-base leading-7 text-indigo-100">
              VivaGuard AI helps conduct secure online viva examinations
              through intelligent face detection, multi-camera monitoring,
              and AI-powered proctoring.
            </p>

            <div className="space-y-5">
              <div className="flex items-center gap-4">
                <div className="rounded-lg bg-white/10 p-3">
                  <ShieldCheck size={22} />
                </div>
                <div>
                  <h3 className="font-semibold">AI-Based Monitoring</h3>
                  <p className="text-sm text-indigo-200">
                    Intelligent examination monitoring.
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-4">
                <div className="rounded-lg bg-white/10 p-3">
                  <GraduationCap size={22} />
                </div>
                <div>
                  <h3 className="font-semibold">Student and Examiner Access</h3>
                  <p className="text-sm text-indigo-200">
                    Separate dashboards for each account type.
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-4">
                <div className="rounded-lg bg-white/10 p-3">
                  <Lock size={22} />
                </div>
                <div>
                  <h3 className="font-semibold">Secure Authentication</h3>
                  <p className="text-sm text-indigo-200">
                    Protected account access.
                  </p>
                </div>
              </div>
            </div>
          </div>

          <p className="relative z-10 text-xs text-indigo-300">
            © {new Date().getFullYear()} VivaGuard AI. All rights reserved.
          </p>
        </div>

        {/* RIGHT SIDE */}
        <div className="flex items-center justify-center px-5 py-10 sm:px-10">
          <div className="w-full max-w-xl">

            <div className="mb-8 text-center lg:hidden">
              <div className="mb-3 inline-flex rounded-2xl bg-indigo-100 p-4 text-indigo-700">
                <ShieldCheck size={34} />
              </div>
              <h1 className="text-2xl font-bold text-slate-900">
                VivaGuard AI
              </h1>
              <p className="text-sm text-slate-500">
                Intelligent Viva Proctoring System
              </p>
            </div>

            <div className="rounded-2xl bg-white p-6 shadow-xl shadow-slate-200/70 sm:p-9">

              <div className="mb-7">
                <h2 className="text-2xl font-bold text-slate-900">
                  {mode === 'login' ? 'Welcome Back' : 'Create Your Account'}
                </h2>

                <p className="mt-2 text-sm text-slate-500">
                  Sign in to continue or create a new account.
                </p>
              </div>

              {/* MODE TABS */}
              <div className="mb-7 grid grid-cols-2 rounded-xl bg-slate-100 p-1">
                <button
                  type="button"
                  onClick={() => switchMode('login')}
                  className={`rounded-lg px-4 py-3 text-sm font-semibold transition ${
                    mode === 'login'
                      ? 'bg-white text-indigo-700 shadow-sm'
                      : 'text-slate-500 hover:text-slate-800'
                  }`}
                >
                  Sign In
                </button>

                <button
                  type="button"
                  onClick={() => switchMode('signup')}
                  className={`rounded-lg px-4 py-3 text-sm font-semibold transition ${
                    mode === 'signup'
                      ? 'bg-white text-indigo-700 shadow-sm'
                      : 'text-slate-500 hover:text-slate-800'
                  }`}
                >
                  Sign Up
                </button>
              </div>

              {/* SUCCESS MESSAGE */}
              {success && (
                <div className="mb-5 flex items-start gap-3 rounded-xl border border-green-200 bg-green-50 p-4 text-sm text-green-800">
                  <CheckCircle2 className="mt-0.5 shrink-0" size={19} />
                  <p>{success}</p>
                </div>
              )}

              {/* ERROR MESSAGE */}
              {error && (
                <div className="mb-5 flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
                  <AlertCircle className="mt-0.5 shrink-0" size={19} />
                  <p>{error}</p>
                </div>
              )}

              <form onSubmit={handleSubmit} className="space-y-5">

                {/* SIGN IN */}
                {mode === 'login' && (
                  <>
                    <div>
                      <label className={labelClass}>
                        Sign In As
                      </label>

                      <div className="grid grid-cols-2 gap-3">
                        <button
                          type="button"
                          onClick={() => setRole('student')}
                          className={`flex items-center justify-center gap-2 rounded-xl border p-3 text-sm font-semibold transition ${
                            role === 'student'
                              ? 'border-indigo-600 bg-indigo-50 text-indigo-700'
                              : 'border-slate-300 text-slate-600 hover:bg-slate-50'
                          }`}
                        >
                          <GraduationCap size={19} />
                          Student
                        </button>

                        <button
                          type="button"
                          onClick={() => setRole('examiner')}
                          className={`flex items-center justify-center gap-2 rounded-xl border p-3 text-sm font-semibold transition ${
                            role === 'examiner'
                              ? 'border-indigo-600 bg-indigo-50 text-indigo-700'
                              : 'border-slate-300 text-slate-600 hover:bg-slate-50'
                          }`}
                        >
                          <ShieldCheck size={19} />
                          Examiner
                        </button>
                      </div>
                    </div>

                    <div>
                      <label className={labelClass}>
                        Email ID or Username
                      </label>

                      <div className="relative">
                        <Mail
                          className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400"
                          size={19}
                        />
                        <input
                          type="text"
                          value={identifier}
                          onChange={(e) => setIdentifier(e.target.value)}
                          placeholder="Enter Email ID or Username"
                          autoComplete="username"
                          className={inputClass}
                          required
                        />
                      </div>
                    </div>

                    <div>
                      <label className={labelClass}>
                        Password
                      </label>

                      <div className="relative">
                        <Lock
                          className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400"
                          size={19}
                        />
                        <input
                          type={showPassword ? 'text' : 'password'}
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                          placeholder="Enter your password"
                          autoComplete="current-password"
                          className={`${inputClass} pr-12`}
                          required
                        />

                        <button
                          type="button"
                          onClick={() => setShowPassword(!showPassword)}
                          className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                          aria-label={showPassword ? 'Hide password' : 'Show password'}
                        >
                          {showPassword ? <EyeOff size={19} /> : <Eye size={19} />}
                        </button>
                      </div>
                    </div>
                  </>
                )}

                {/* SIGN UP */}
                {mode === 'signup' && (
                  <>
                    <div>
                      <label className={labelClass}>Full Name</label>
                      <div className="relative">
                        <User
                          className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400"
                          size={19}
                        />
                        <input
                          type="text"
                          value={fullName}
                          onChange={(e) => setFullName(e.target.value)}
                          placeholder="Enter your full name"
                          className={inputClass}
                          autoComplete="name"
                          required
                        />
                      </div>
                    </div>

                    <div>
                      <label className={labelClass}>Username</label>
                      <div className="relative">
                        <UserPlus
                          className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400"
                          size={19}
                        />
                        <input
                          type="text"
                          value={username}
                          onChange={(e) => setUsername(e.target.value)}
                          placeholder="Choose a username"
                          className={inputClass}
                          autoComplete="username"
                          required
                        />
                      </div>
                    </div>

                    <div>
                      <label className={labelClass}>Roll Number</label>
                      <div className="relative">
                        <Hash
                          className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400"
                          size={19}
                        />
                        <input
                          type="text"
                          value={rollNumber}
                          onChange={(e) => setRollNumber(e.target.value)}
                          placeholder="Enter your roll number"
                          className={inputClass}
                          required
                        />
                      </div>
                    </div>

                    <div>
                      <label className={labelClass}>Degree</label>
                      <div className="relative">
                        <GraduationCap
                          className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400"
                          size={19}
                        />
                        <input
                          type="text"
                          value={degree}
                          onChange={(e) => setDegree(e.target.value)}
                          placeholder="Example: B.E, B.Tech, M.E"
                          className={inputClass}
                          required
                        />
                      </div>
                    </div>

                    <div>
                      <label className={labelClass}>Department</label>
                      <div className="relative">
                        <BookOpen
                          className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400"
                          size={19}
                        />
                        <input
                          type="text"
                          value={department}
                          onChange={(e) => setDepartment(e.target.value)}
                          placeholder="Enter your department"
                          className={inputClass}
                          required
                        />
                      </div>
                    </div>

                    <div>
                      <label className={labelClass}>Semester</label>
                      <div className="relative">
                        <BookOpen
                          className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400"
                          size={19}
                        />
                        <input
                          type="text"
                          value={semester}
                          onChange={(e) => setSemester(e.target.value)}
                          placeholder="Example: 1, 2, 3 or 4"
                          className={inputClass}
                          required
                        />
                      </div>
                    </div>

                    <div>
                      <label className={labelClass}>Email ID</label>
                      <div className="relative">
                        <Mail
                          className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400"
                          size={19}
                        />
                        <input
                          type="email"
                          value={email}
                          onChange={(e) => setEmail(e.target.value)}
                          placeholder="Enter your email address"
                          className={inputClass}
                          autoComplete="email"
                          required
                        />
                      </div>
                    </div>

                    <div>
                      <label className={labelClass}>Password</label>
                      <div className="relative">
                        <Lock
                          className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400"
                          size={19}
                        />
                        <input
                          type={showPassword ? 'text' : 'password'}
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                          placeholder="Create a password"
                          className={`${inputClass} pr-12`}
                          autoComplete="new-password"
                          required
                        />
                        <button
                          type="button"
                          onClick={() => setShowPassword(!showPassword)}
                          className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                          aria-label={showPassword ? 'Hide password' : 'Show password'}
                        >
                          {showPassword ? <EyeOff size={19} /> : <Eye size={19} />}
                        </button>
                      </div>

                      <p className="mt-2 text-xs leading-5 text-slate-500">
                        Password must contain at least 8 characters,
                        uppercase and lowercase letters, a number,
                        and a special character (@#$%&amp;*!_).
                      </p>
                    </div>

                    <div>
                      <label className={labelClass}>Confirm Password</label>
                      <div className="relative">
                        <Lock
                          className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400"
                          size={19}
                        />
                        <input
                          type={showConfirmPassword ? 'text' : 'password'}
                          value={confirmPassword}
                          onChange={(e) => setConfirmPassword(e.target.value)}
                          placeholder="Enter your password again"
                          className={`${inputClass} pr-12`}
                          autoComplete="new-password"
                          required
                        />
                        <button
                          type="button"
                          onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                          className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                          aria-label={showConfirmPassword ? 'Hide password' : 'Show password'}
                        >
                          {showConfirmPassword ? <EyeOff size={19} /> : <Eye size={19} />}
                        </button>
                      </div>
                    </div>
                  </>
                )}

                {/* SUBMIT BUTTON */}
                <button
                  type="submit"
                  disabled={loading}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-3.5 font-semibold text-white shadow-lg shadow-indigo-200 transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {loading ? (
                    <>
                      <span className="h-5 w-5 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                      Please wait...
                    </>
                  ) : mode === 'login' ? (
                    <>
                      <Lock size={19} />
                      Sign In
                    </>
                  ) : (
                    <>
                      <UserPlus size={19} />
                      Create Account
                    </>
                  )}
                </button>
              </form>

              <div className="mt-6 text-center text-sm text-slate-500">
                {mode === 'login' ? (
                  <p>
                    Don't have an account?{' '}
                    <button
                      type="button"
                      onClick={() => switchMode('signup')}
                      className="font-semibold text-indigo-600 hover:text-indigo-800"
                    >
                      Sign Up
                    </button>
                  </p>
                ) : (
                  <p>
                    Already have an account?{' '}
                    <button
                      type="button"
                      onClick={() => switchMode('login')}
                      className="font-semibold text-indigo-600 hover:text-indigo-800"
                    >
                      Sign In
                    </button>
                  </p>
                )}
              </div>
            </div>

            <p className="mt-6 text-center text-xs text-slate-400">
              Secure access to VivaGuard AI
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};
