# -*- coding: utf-8 -*-
#
# pygenda_util.py
# Miscellaneous utility functions for Pygenda.
#
# Copyright (C) 2022-2026 Matthew Lewis
#
# This file is part of Pygenda.
#
# Pygenda is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, version 3.
#
# Pygenda is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU
# General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Pygenda. If not, see <https://www.gnu.org/licenses/>.


from calendar import day_abbr,month_abbr
from icalendar import cal as iCal, Event as iEvent, Todo as iTodo
from icalendar.prop import vBoolean
from datetime import date, time, datetime, timedelta, tzinfo, timezone
from dateutil import tz as du_tz
from tzlocal import get_localzone
from copy import deepcopy
import locale
from typing import Tuple, Any, Union, Optional

from .pygenda_config import Config


# Class for an "occurrence": an event/date pair
# Useful when handling repeating entries, as it specifies which occurrence
class Occurrence:
    def __init__(self, entry:Union[iEvent,iTodo], datetime:date):
        self.en = entry
        self.dt = datetime

    def with_orig_tz(self) -> 'Occurrence':
        # Returns Occurrence with tzinfo as in entry start time
        if not isinstance(self.dt, datetime):
            return self
        start_dt = self.en['DTSTART'].dt
        if not isinstance(start_dt, datetime) or start_dt.tzinfo is None:
            if self.dt.tzinfo is None:
                ret_dt = self.dt
            else:
                ret_dt = self.dt.astimezone(get_local_tz())
                ret_dt = ret_dt.replace(tzinfo=None)
        else:
            # Both start & occurrence dates are datetimes, start has tzinfo
            if self.dt.tzinfo == start_dt.tzinfo:
                return self
            ret_dt = self.dt.astimezone(start_dt.tzinfo)
        return Occurrence(self.en, ret_dt)

    def to_new_single_entry(self) -> Union[iEvent,iTodo]:
        # Returns an entry equivalent to a non-repeating entry at self.dt
        if 'DTSTART' not in self.en:
            raise NameError('Have managed to get an occurrence with no DTSTART')
        ret = deepcopy(self.en)
        for attr in ['UID','DTSTART','RRULE','EXDATE']:
            if attr in ret:
                del(ret[attr])
        # Strip all properties starting 'X-' (e.g. anniversary attribs)
        for attr,_ in self.en.items():
            if attr[:2] == 'X-':
                del(ret[attr])
        occ_dt = self.with_orig_tz().dt
        dt_diff = occ_dt - self.en['DTSTART'].dt
        ret.add('DTSTART', occ_dt)
        for attr in ['DTEND','DUE']:
            if attr in ret:
                del(ret[attr])
                ret.add(attr, self.en[attr].dt + dt_diff)
        return ret


def datetime_to_date(dt:date) -> date:
    # Extract date from datetime object (which might be a date)
    try:
        return dt.date() # type:ignore[no-any-return,attr-defined]
    except AttributeError:
        return dt


def datetime_to_time(dt:date):
    # Extract time from datetime object.
    # Return False if no time component.
    try:
        return dt.time() # type:ignore[attr-defined]
    except AttributeError:
        return False


# For some calculations, we need to have a timezone that is "aware" of
# summer time changes to make correct, e.g. hourly, calculations
try:
    _local_tz = get_localzone() # type:tzinfo
    if not hasattr(_local_tz,'unwrap_shim') and hasattr(_local_tz,'zone'):
        # Old tzlocal API, so need to create tzinfo object
        _local_tz = du_tz.gettz(_local_tz.zone) # type:ignore
except:
    # Fallback method for Linuxes:
    _local_tz = du_tz.tzfile('/etc/localtime')


def get_local_tz() -> Any:
    # Getter. Can be assumed to return a zoneinfo object.
    return _local_tz

def _set_local_tz(zinfo:Any) -> None:
    # Setter for test code - so we can run tests in different time zones.
    # Users should set time from the system, not an agenda app!
    global _local_tz
    _local_tz = zinfo


def date_to_datetime(dt:date, tz:Union[tzinfo,bool]=None) -> datetime:
    # Return datetime from dt argument. Set time to midnight if no time.
    # If tz parameter is not None/False, and dt has no timezone, add tz (True -> add local timezone)
    # Hence this function can be used to guarantee we have datetime with a timezone
    dt_ret= dt if isinstance(dt,datetime) else datetime(dt.year,dt.month,dt.day)
    if tz and dt_ret.tzinfo is None:
        dt_ret = dt_ret.replace(tzinfo=_local_tz if tz is True else tz) # type:ignore[arg-type]
    return dt_ret


def end_dt_occ(occ:Occurrence) -> Optional[date]:
    # Return end date(time) of an Occurrence object.
    # Calculated from duration if needed; is None if no end/duration.
    start = occ.dt
    if 'DTEND' in occ.en:
        root_dt = occ.en['DTSTART'].dt
        if isinstance(start, datetime):
            root_dt = date_to_datetime(root_dt,start.tzinfo)
        d = start - root_dt
        end = occ.en['DTEND'].dt + d # type:Optional[date]
    elif 'DURATION' in occ.en:
        end = start + occ.en['DURATION'].dt
    else:
        end = None
    return end


def format_time(dt, aslocal:bool=False) -> str:
    # Return time as string, formatted according to app config settings.
    # Argument 'dt' can be a time or a datetime.
    # If aslocal is True, convert time to local device time before formatting.
    if aslocal and dt.tzinfo:
        dt = dt.astimezone()
    if Config.get_bool('global','24hr'):
        fmt = '{hr:02d}{hs:s}{min:02d}'
        return fmt.format(hr=dt.hour, min=dt.minute, hs=Config.get('global','time_sep'))
    else:
        fmt = '{hr:d}{hs:s}{min:02d}{ampm:s}'
        return fmt.format(hr=(dt.hour-1)%12+1, min=dt.minute, ampm = 'pm' if dt.hour>11 else 'am', hs=Config.get('global','time_sep'))


def format_compact_time(dt, aslocal:bool=False) -> str:
    # Return time as string, according to app config settings.
    # Compact if 12hr set & minutes=0: e.g. '1pm' rather than '1:00pm'
    # Argument 'dt' can be a time or a datetime.
    # If aslocal is True, convert time to local device time before formatting.
    if aslocal and dt.tzinfo:
        dt = dt.astimezone()
    if Config.get_bool('global','24hr'):
        fmt = '{hr:02d}{hs:s}{min:02d}'
        return fmt.format(hr=dt.hour, min=dt.minute, hs=Config.get('global','time_sep'))
    else:
        if dt.minute:
            fmt = '{hr:d}{hs:s}{min:02d}{ampm:s}'
        else:
            fmt = '{hr:d}{ampm:s}'
        return fmt.format(hr=(dt.hour-1)%12+1, min=dt.minute, ampm = 'pm' if dt.hour>11 else 'am', hs=Config.get('global','time_sep'))


def format_compact_date(dt:date, show_year:bool, aslocal:bool=False) -> str:
    # Return date as string, with abbreviated day/month names.
    # If aslocal is True, convert time to local device time before formatting.
    if aslocal and isinstance(dt,datetime) and dt.tzinfo:
        dt = dt.astimezone()
    if show_year:
        fmt = '{day:s} {date:d} {mon:s}, {yr:d}'
    else:
        fmt = '{day:s} {date:d} {mon:s}'
    return fmt.format(day=day_abbr[dt.weekday()], date=dt.day, mon=month_abbr[dt.month], yr=dt.year)


def format_compact_datetime(dt:datetime, show_year:bool, aslocal:bool=False) -> str:
    # Return datetime as string, with abbreviated day/month names, compact time.
    # If aslocal is True, convert time to local device time before formatting.
    if aslocal and isinstance(dt,datetime) and dt.tzinfo:
        dt = dt.astimezone()
    if show_year:
        fmt = '{day:s} {date:d} {mon:s}, {yr:d}, {tm:s}'
    else:
        fmt = '{day:s} {date:d} {mon:s}, {tm:s}'
    return fmt.format(day=day_abbr[dt.weekday()], date=dt.day, mon=month_abbr[dt.month], yr=dt.year, tm=format_compact_time(dt))


def tzinfo_display_name(idt) -> Optional[str]:
    # Return name for timezone given idt, a datetime element of an iEvent/iTodo
    if 'TZID' in idt.params:
        nm = idt.params['TZID'] # type:str
        if nm:
            sl = nm.rfind('/')
            if sl>=0:
                nm = nm[sl+1:]
            nm = nm.replace('_',' ')
            return nm
    if idt.dt.tzinfo is not None:
        return(str(idt.dt.tzinfo))
    return None


def day_in_week(dt:date) -> int:
    # Return the day number of dt in the week
    # Depends on config setting global/start_week_day
    day = dt.weekday()
    start_day_conf = Config.get_int('global', 'start_week_day')
    start_day = 0 if start_day_conf is None else start_day_conf # type:int
    return (day-start_day)%7


def start_of_week(dt:date) -> date:
    # Return first day of week containing dt
    # Depends on config setting global/start_week_day
    return dt - timedelta(days=day_in_week(dt))


def dt_lte(dt_a:date, dt_b:date) -> bool:
    # Return True if dt_a <= dt_b
    # dt_a and dt_b can be dates/datetimes independently.
    # The main purpose of this function is to sort events for display.
    # Hence if comparing a date to a datetime, take date as midnight
    # at start of day in local timezone.
    if isinstance(dt_a,datetime) or isinstance(dt_b,datetime):
        return date_to_datetime(dt_a,True) <= date_to_datetime(dt_b,True)
    return dt_a <= dt_b


def dt_lt(dt_a:date, dt_b:date) -> bool:
    # Return True if dt_a < dt_b
    # dt_a and dt_b can be dates/datetimes independently.
    # The main purpose of this function is to sort events for display.
    # Hence if comparing a date to a datetime, take date as midnight
    # at start of day in local timezone.
    if isinstance(dt_a,datetime) or isinstance(dt_b,datetime):
        return date_to_datetime(dt_a,True) < date_to_datetime(dt_b,True)
    return dt_a < dt_b


# We want to be able to sort events/todos by datetime.
# These functions return the relevant datetime for comparison.
def _event_sort_dt(self) -> date:
    return self['DTSTART'].dt # type:ignore[no-any-return]

def _todo_sort_dt(self) -> date:
    return self['DUE'].dt # type:ignore[no-any-return]

iCal.Event._sort_dt = _event_sort_dt
iCal.Todo._sort_dt = _todo_sort_dt


# And these functions do the comparison between events/todos.
def _event_lt(self, other) -> bool:
    # Return True if start date/time of self < start date/time of other
    return dt_lt(self['DTSTART'].dt, other._sort_dt())

def _todo_lt(self, other) -> bool:
    # Return True if start date/time of self < start date/time of other
    return dt_lt(self['DUE'].dt, other._sort_dt())

# Attach methods to classes so they will be used to sort
iCal.Event.__lt__ = _event_lt
iCal.Todo.__lt__ = _todo_lt


def dt_add_delta(dt:date, delta:timedelta) -> datetime:
    # Return dt+delta, taking into account things like daylight savings
    # changeover etc.
    r = date_to_datetime(dt, True)
    if delta.days:
        # Add days with timezone - at DST crossover days can have 23/25 hours
        r += timedelta(days=delta.days)
        delta = timedelta(seconds=delta.seconds,microseconds=delta.microseconds)
    # Add seconds in UTC because then there's no DST to worry about
    r_utc = r.astimezone(timezone.utc)
    r_utc += delta
    # Convert back to localtime for return
    r = r_utc.astimezone(_local_tz)
    return r


def guess_date_ord_from_locale() -> str:
    # Try to divine order of date (day/mon/yr mon/day/yr etc.) from locale.
    # Return a string like 'DMY' 'MDY' etc.
    dfmt = locale.nl_langinfo(locale.D_FMT) # E.g. '%x', '%m/%d/%Y'
    # To cope with dfmt=='%x': format a time & look at result
    st = date(year=3333,month=11,day=22).strftime(dfmt)
    ret = ''
    for ch in st:
        if ch=='3':
            if not ret or ret[-1]!='Y':
                ret += 'Y'
        elif ch=='1':
            if not ret or ret[-1]!='M':
                ret += 'M'
        elif ch=='2':
            if not ret or ret[-1]!='D':
                ret += 'D'
    return ret if len(ret)==3 else 'YMD'


def guess_date_sep_from_locale() -> str:
    # Try to divine date separator (/, -, etc.) from locale.
    dfmt = locale.nl_langinfo(locale.D_FMT)
    # To cope with dfmt=='%x': format a time & look at result
    st = date(year=1111,month=11,day=11).strftime(dfmt)
    for ch in st:
        if ch!='1':
            return ch
    return '-' # fallback


def guess_time_sep_from_locale() -> str:
    # Try to divine time separator (:, etc.) from locale.
    tfmt = locale.nl_langinfo(locale.T_FMT) # E.g. '%r', '%H:%M:%S'
    # To cope with tfmt=='%x': format a time & look at result
    st = time(hour=11,minute=11,second=11).strftime(tfmt)
    for ch in st:
        if ch!='1':
            return ch
    return ':' # fallback


def guess_date_fmt_text_from_locale() -> str:
    # Try to divine date formatting string from locale
    dtfmt = locale.nl_langinfo(locale.D_T_FMT) # includes time element
    ret = ''
    i = 0
    incl = True # including chars
    fmtch = False # formatting character
    while i < len(dtfmt):
        ch = dtfmt[i]
        if ch=='%' and not fmtch and dtfmt[i+1] in 'HIMRSTXZfklnprstz':
            incl = False # skip these until space char
        if incl:
            if fmtch and ch in 'aby':
                ch = ch.upper() # uppercase version for full day/month/year
            ret += ch
            fmtch = (ch=='%') # Boolean - next char is formatting char
        if ch==' ':
            incl = True
        i += 1
    return ret if ret else '%A, %B %-d, %Y' # fallback


def parse_timedelta(s:str) -> timedelta:
    # Parse a sting like "1h30m" to timedelta.
    # Used to parse config file entries.
    MAP = {
        'd': lambda a: timedelta(days=a),
        'h': lambda a: timedelta(hours=a),
        'm': lambda a: timedelta(minutes=a),
        's': lambda a: timedelta(seconds=a),
        }
    s = s.lower()
    td = timedelta()
    i = 0
    while i < len(s):
        j = i
        while s[j] not in MAP:
            j += 1
            if j == len(s):
                return td
        try:
            n = int(s[i:j])
        except ValueError:
            break
        td += MAP[s[j]](n)
        i = j+1
    return td


def utc_now_stamp() -> datetime:
    # Return current time suitable for use as an iCalendar timestamp.
    # Spec says it must be UTC. iCal stuctures go to second accuracy.
    return datetime.now(timezone.utc).replace(microsecond=0)


def test_anniversary(ev:iCal.Event) -> int:
    # Return 0 if event is not an Anniversary.
    # Return 1 if event is an Anniversary of a type Pygenda can edit.
    # Return -1 if event is an Anniversary, but NOT a type Pygenda
    #           can edit - e.g. by weekday of month.

    # Use custom iCal property 'X-PYGENDA-ANNIVERSARY'
    if 'X-PYGENDA-ANNIVERSARY' in ev:
        if not vBoolean.from_ical(ev['X-PYGENDA-ANNIVERSARY']):
            return 0
    # Check 'X-EPOCAGENDAENTRYTYPE' for compatibility with EPOC
    elif ('X-EPOCAGENDAENTRYTYPE' not in ev) or (ev['X-EPOCAGENDAENTRYTYPE'] != 'ANNIVERSARY'):
        return 0

    # Check other properties are valid (e.g. yearly repeat).
    try:
        rr = ev['RRULE']
        if rr['FREQ'][0] != 'YEARLY':
            return 0 # Some other type of repeat
    except KeyError:
        return 0 # No RRULE or no FREQ, so not a repeating entry

    # By definition, Anniversaries cannot have exceptions
    if 'EXDATE' in ev:
        # Check it's not an empty collection of exceptions
        exdt = ev['EXDATE']
        if isinstance(exdt,list):
            if len(exdt)>0:
                return 0
        elif len(exdt.dts)>0:
            return 0

    expected = 1
    if 'INTERVAL' in rr:
        if int(rr['INTERVAL'][0]) != 1:
            return 0
        expected += 1
    if len(rr) != expected:
        return -1 # Can't edit anniv with other elements, e.g. BYDAY
    return 1
