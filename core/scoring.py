"""Bounded, ordered synthetic-demo pass/RQI core; no Kafka, health truth or IO.

All thresholds are explicitly PROPOSED in scoring.dev.json. No missing traffic,
reference or health evidence becomes an assumed healthy zero. Recovery is the
retained-input contract of the adapter, not durable local state.
"""
from collections import defaultdict
from copy import deepcopy
from datetime import datetime, timedelta
import hashlib
import json
import math
from statistics import median
from core.contracts import validate, finite_tree
from core.events import utc_text

ALGO = 'pass-rqi-demo-v1'


def ident(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def dt(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00'))


def seconds(a, b):
    return (dt(b) - dt(a)).total_seconds()


def envelope(kind, source, payload, key, now, config, revision=1, source_ids=None):
    e = dict(schema_version='1.0', event_type=kind, event_id=key,
             sim_run_id=source['sim_run_id'], producer_id='road-qi-'+kind,
             event_time=source['event_time'], ingested_at=source['ingested_at'],
             processed_at=now, revision=revision, segment_id=source['segment_id'],
             direction_id=source['direction_id'], geometry_version=source['geometry_version'],
             parameter_version=config['parameter_version'], algo_version=ALGO,
             source_event_ids=source_ids or [source['event_id']], payload=payload)
    if kind == 'pass_observation':
        e.update(asset_id=source['asset_id'], trip_id=source['trip_id'])
    return validate(e, kind)


def check_config(c):
    required = {'stop_speed_max_kmh','stop_min_s','max_gap_s','min_moving_samples',
                'min_observed_distance_m','baseline_min_samples','baseline_min_distance_m',
                'baseline_lookback_m','baseline_lookback_s','min_covered_fraction',
                'ratio_poor','ratio_good','density_low_max','n_min_vehicles','window_s',
                'rqi_poor_max','rqi_good_min','hcr_max_deg_s','grade_max_pct','throttle_high_pct',
                'k_recover','rqi_half_life_s','evidence_max_age_s','evidence_conf_min','heartbeat_s','max_records','terminal_emit_fraction'}
    if set(c) != required | {'parameter_version'} or not c['parameter_version'].startswith('PROPOSED-'):
        raise ValueError('scoring_requires_explicit_proposed_dev_profile')
    for k in required:
        if type(c[k]) not in (int,float) or not math.isfinite(c[k]) or c[k] <= 0:
            raise ValueError('scoring_invalid_parameter_'+k)
    for k in ['min_moving_samples','baseline_min_samples','n_min_vehicles','k_recover','max_records']:
        if type(c[k]) is not int: raise ValueError('scoring_integer_parameter_required')
    if not (0<c['ratio_poor']<c['ratio_good']<=1 and 0<c['min_covered_fraction']<=1 and 0<c['terminal_emit_fraction']<=1
            and 0<c['rqi_poor_max']<c['rqi_good_min']<100 and 0<c['evidence_conf_min']<1):
        raise ValueError('scoring_invalid_bounds')
    return c


class PassBuilder:
    """Per-asset sessions; baseline frozen on entry, excludes candidate segment.

    A match gap breaks a pass and disqualifies it from baseline context. Pending
    hysteresis diagnostics are conservatively gaps, not invented coverage.
    Terminal segments emit at configured near-end progress, then suppress further points
    until exit; incomplete terminal passes remain open (no wall-clock timeout).
    """
    def __init__(self, references, config):
        self.c = check_config(config)
        self.refs = {(r['segment_id'],r['direction_id']):r for r in references}
        self.active = {}
        self.history = defaultdict(list)
        self.sequence = defaultdict(int)
        self.seen = {}
        self.last_time = {}
        self.terminal = {}

    def handle(self, event, now):
        validate(event, 'matched_position')
        identity = (event['sim_run_id'],event['event_id'],event['revision'])
        digest = ident({k:v for k,v in event.items() if k not in ('processed_at','ingested_at')})
        if identity in self.seen:
            if self.seen[identity] != digest: raise ValueError('source_identity_conflict')
            return []
        if event['revision'] != 1:
            raise ValueError('scoring_matched_revisions_not_supported')
        self.seen[identity] = digest
        session = (event['sim_run_id'],event['asset_id'],event['trip_id'])
        t = event['event_time']
        if session in self.last_time and dt(t) <= dt(self.last_time[session]): return []
        self.last_time[session] = t
        p = event['payload']
        key = (p['segment_id'],p['direction_id']) if p['match_status']=='matched' else None
        previous = self.active.get(session)
        out = []
        gap = previous and seconds(previous['events'][-1]['event_time'],t)>self.c['max_gap_s']
        # Unmatched points can be transient segment-switch diagnostics. Closing
        # conservatively as partial avoids inventing travel through those gaps.
        if previous and key is None and not gap:
            return out  # Hold through short unmatched gaps; never add their samples.
        if previous and (previous['key'] != key or gap):
            out.append(self.finish(session, now, partial=key is None or gap))
        if key is None: return out
        ref = self.refs.get(key)
        if ref is None or p['geometry_version'] != ref['payload']['geometry_version']:
            raise ValueError('scoring_reference_geometry_mismatch')
        if session in self.terminal:
            if self.terminal[session] == key: return out
            del self.terminal[session]
        if session not in self.active:
            history = [h for h in self.history[session]
                       if 0<=seconds(h['exit_time'],t)<=self.c['baseline_lookback_s']]
            self.history[session] = history
            comparable = [h for h in history if h['key'] != key
                          and h['road_type']==ref['payload']['road_type'] and h['key'][1]==key[1]]
            kept=[]; distance=0
            for h in reversed(comparable):
                if distance+h['distance'] > self.c['baseline_lookback_m']: break
                kept.append(h); distance+=h['distance']
            speeds=[v for h in kept for v in h['speeds']]
            valid=len(speeds)>=self.c['baseline_min_samples'] and distance>=self.c['baseline_min_distance_m']
            self.sequence[session] += 1
            self.active[session]=dict(key=key,events=[],reference=median(speeds) if valid else None,
                 reference_samples=len(speeds),reference_distance=distance,
                 reference_duration=sum(h['duration'] for h in kept),
                 pass_id=ident(session,key,self.sequence[session],t))
        self.active[session]['events'].append(deepcopy(event))
        if not ref['payload']['next_segments'] and p['along_segment_m']>=ref['payload']['length_km']*1000*self.c['terminal_emit_fraction']:
            out.append(self.finish(session,now,partial=True))
            self.terminal[session]=key
        return out

    def finish(self, session, now, partial):
        state=self.active.pop(session); events=state['events']; first,last=events[0],events[-1]
        key=state['key']; ref=self.refs[key]['payload']; c=self.c
        def moving(e):
            p=e['source_position']; return p['speed_kmh']>c['stop_speed_max_kmh'] and p.get('ignition_on',True)
        speeds=[e['source_position']['speed_kmh'] for e in events if moving(e)]
        elapsed=seconds(first['event_time'],last['event_time']); moving_s=stopped_s=distance=stop_run=max_stop=0
        hcr=0; moving_distance=0
        for a,b in zip(events,events[1:]):
            span=seconds(a['event_time'],b['event_time'])
            delta=max(0,b['payload']['along_segment_m']-a['payload']['along_segment_m'])
            distance+=delta
            if moving(a) and moving(b): moving_s+=span; moving_distance+=delta;stop_run=0
            else: stopped_s+=span;stop_run+=span;max_stop=max(max_stop,stop_run)
            ha,hb=a['source_position'].get('heading_deg'),b['source_position'].get('heading_deg')
            if ha is not None and hb is not None and span>0:
                hcr=max(hcr,abs((hb-ha+180)%360-180)/span)
        coverage=min(1,moving_distance/(ref['length_km']*1000))
        speed=median(speeds) if speeds else None
        ratio=speed/state['reference'] if speed is not None and state['reference'] else None
        reasons=[]
        if ratio is None: reasons.append('journey_reference_unavailable')
        if len(speeds)<c['min_moving_samples'] or moving_distance<c['min_observed_distance_m'] or coverage<c['min_covered_fraction']:
            reasons.append('insufficient_moving_coverage')
        if hcr>c['hcr_max_deg_s']: reasons.append('curve_or_junction')
        throttle=[e['source_position']['throttle_position_pct'] for e in events if 'throttle_position_pct' in e['source_position']]
        rpm=[e['source_position']['engine_rpm'] for e in events if 'engine_rpm' in e['source_position']]
        grade=[e['payload']['gradient_pct'] for e in events if e['payload']['gradient_pct'] is not None]
        if grade and throttle and max(grade)>c['grade_max_pct'] and median(throttle)>=c['throttle_high_pct']:
            reasons.append('supported_climb')
        if not grade or not throttle: reasons.append('climb_evidence_unavailable')
        if any(e['source_position'].get('heading_deg') is None for e in events): reasons.append('heading_evidence_unavailable')
        payload=dict(pass_id=state['pass_id'],asset_id=session[1],trip_id=session[2],asset_class=first.get('asset_class','unknown'),
            road_type=ref['road_type'],enter_time=first['event_time'],exit_time=last['event_time'],
            distance_m=distance,moving_distance_m=moving_distance,covered_fraction=coverage,elapsed_time_s=elapsed,
            moving_time_s=moving_s,stopped_time_s=stopped_s,
            moving_median_speed_kmh=speed,moving_p10_speed_kmh=sorted(speeds)[int((len(speeds)-1)*.1)] if speeds else None,
            moving_min_speed_kmh=min(speeds) if speeds else None,elapsed_mean_speed_kmh=3.6*distance/elapsed if elapsed else None,
            n_moving_samples=len(speeds),stop_detected=max_stop>=c['stop_min_s'],stop_zone_overlap=stopped_s>0,
            partial=bool(partial),reference_valid=state['reference'] is not None,journey_reference_speed_kmh=state['reference'],
            reference_source='preceding_comparable_moving_passes' if state['reference'] else 'unavailable',
            reference_samples=state['reference_samples'],reference_distance_m=state['reference_distance'],
            reference_duration_s=state['reference_duration'],speed_drop_ratio=ratio,
            match_quality=min(e['payload']['match_quality'] for e in events),
            gps_quality_status='known' if all(e['payload']['gps_quality_status']=='known' for e in events) else 'unknown',
            median_throttle_pct=median(throttle) if throttle else None,median_engine_rpm=median(rpm) if rpm else None,
            max_gradient_pct=max(grade) if grade else None,heading_change_max_deg_s=hcr,reasons=reasons)
        # Unknown partial/gap passes and slow candidates never feed later baselines.
        if not partial and speeds and coverage>=c['min_covered_fraction'] and hcr<=c['hcr_max_deg_s'] and 'supported_climb' not in reasons and (ratio is None or ratio>=c['ratio_good']):
            self.history[session].append(dict(key=key,exit_time=last['event_time'],road_type=ref['road_type'],
                 speeds=speeds,distance=moving_distance,duration=moving_s))
        source=dict(last,segment_id=key[0],direction_id=key[1],geometry_version=ref['geometry_version'])
        return envelope('pass_observation',source,payload,state['pass_id'],now,c,
                        source_ids=[first['event_id']] if first['event_id']==last['event_id'] else [first['event_id'],last['event_id']])


class SegmentScorer:
    """Single ordered evidence log: pass observations and explicit traffic records.

    A dedicated one-partition evidence topic orders cross-vehicle state in this
    bounded demo. Traffic may arrive before or after passes; it reevaluates known
    observations. Missing/stale traffic is unknown, never assumed sparse.
    """
    def __init__(self, references, config):
        self.c=check_config(config)
        self.refs={(r['segment_id'],r['direction_id']):r for r in references}
        self.passes={}; self.traffic={}; self.revisions=defaultdict(int)
        self.last={}; self.seen={}; self.latest={}; self.clocks={}; self.problems={}

    def handle(self, event, now):
        kind=event.get('event_type')
        if kind not in ('pass_observation','segment_traffic','sim_control'): raise ValueError('unsupported_scoring_evidence')
        validate(event,kind)
        identity=(event['sim_run_id'],event['event_id'],event['revision'])
        digest=ident({k:v for k,v in event.items() if k not in ('ingested_at','processed_at')})
        if identity in self.seen:
            if self.seen[identity]!=digest: raise ValueError('source_identity_conflict')
            return []
        self.seen[identity]=digest
        if kind=='sim_control':
            run=event['sim_run_id']
            self.clocks[run]=max(self.clocks.get(run,event['event_time']),event['event_time'],key=dt)
            return [self.assess(k,max(self.clocks[run],self.latest[k],key=dt),now) for k in sorted(self.latest) if k[0]==run]
        key=(event['sim_run_id'],event['segment_id'],event['direction_id'])
        if key[1:] not in self.refs: raise ValueError('scoring_unknown_reference')
        if kind=='pass_observation':
            if event['geometry_version']!=self.refs[key[1:]]['payload']['geometry_version']:
                raise ValueError('scoring_reference_geometry_mismatch')
            old=self.passes.get((key,event['payload']['pass_id']))
            if old and old['revision']>=event['revision']: return []
            self.passes[(key,event['payload']['pass_id'])]=deepcopy(event)
        else:
            old=self.traffic.get((key,event['event_id']))
            if not old or old['revision']<event['revision']: self.traffic[(key,event['event_id'])]=deepcopy(event)
        self.latest[key]=max(self.latest.get(key,event['event_time']),event['event_time'],key=dt)
        return [self.assess(key,max(self.latest[key],self.clocks.get(key[0],self.latest[key]),key=dt),now)]

    def assess(self,key,as_of,now):
        c=self.c; ref=self.refs[key[1:]]['payload']
        passes=sorted([v for (k,_),v in self.passes.items() if k==key
                      and 0<=seconds(v['event_time'],as_of)<=c['window_s']],key=lambda x:(x['event_time'],x['event_id']))
        eligible=[]; densities=[]; sources=[]
        reasons=set(); qualities=[];coverages=[]
        for e in passes:
            p=e['payload']
            reasons.update(p['reasons'])
            if (not p['reference_valid'] or p['speed_drop_ratio'] is None or
                p['n_moving_samples']<c['min_moving_samples'] or p['moving_distance_m']<c['min_observed_distance_m'] or
                p['covered_fraction']<c['min_covered_fraction'] or p['heading_change_max_deg_s']>c['hcr_max_deg_s'] or
                'supported_climb' in p['reasons']): continue
            traffic=[v for (k,_),v in self.traffic.items() if k==key
                     and dt(v['payload']['interval_start'])<=dt(p['enter_time'])
                     and dt(v['payload']['interval_end'])>=dt(p['exit_time'])]
            if not traffic:
                reasons.add('traffic_evidence_unavailable');continue
            # Conflicting traffic is conservatively evaluated at maximum density.
            if any(t['payload']['density_vehicles_per_km'] is None for t in traffic):
                reasons.add('traffic_density_unknown');continue
            density=max(t['payload']['density_vehicles_per_km'] for t in traffic)
            densities.append(density);sources.extend(t['event_id'] for t in traffic)
            if density>c['density_low_max']: reasons.add('traffic_not_low');continue
            eligible.append(e)
        # One latest vote per distinct asset, not one vote per message/pass/revision.
        votes={e['asset_id']:e for e in eligible}; supported=list(votes.values())
        n=len(supported); quality=median([e['payload']['match_quality'] for e in supported]) if n else 0
        coverage=median([e['payload']['covered_fraction'] for e in supported]) if n else 0
        penalties=[max(0,min(1,(c['ratio_good']-e['payload']['speed_drop_ratio'])/(c['ratio_good']-c['ratio_poor']))) for e in supported]
        weights=[e['payload']['match_quality']*e['payload']['covered_fraction'] for e in supported]
        term=sum(p*w for p,w in zip(penalties,weights))/sum(weights) if sum(weights)>0 else None
        # Speed-only signal completeness = one of three planned signal families.
        confidence=min(1,n/c['n_min_vehicles'])*quality*coverage/3
        cls='unknown';score=None;last_evidence=None
        if n<c['n_min_vehicles']: reasons.add('insufficient_independent_vehicles')
        if n>=c['n_min_vehicles'] and term is not None:
            score=100*(1-term)
            cls='poor' if score<=c['rqi_poor_max'] else 'good' if score>=c['rqi_good_min'] else 'degraded'
            last_evidence=max((e['event_time'] for e in supported),key=dt)
            confidence*=2**(-max(0,seconds(last_evidence,as_of))/c['rqi_half_life_s'])
        old=self.last.get(key)
        # Evidence expiry never clears a previously observed problem.
        expires=utc_text(dt(last_evidence)+timedelta(seconds=c['evidence_max_age_s'])) if last_evidence else None
        stale=bool(last_evidence and (dt(as_of)>dt(expires) or confidence<c['evidence_conf_min']))
        observed_class,observed_score=cls,score
        if stale: cls='unknown';score=None;reasons.add('evidence_expired_or_low_confidence')
        if cls in ('poor','degraded'):
            bad=[e['event_time'] for e in eligible if e['payload']['speed_drop_ratio']<c['ratio_good']]
            if bad:
                self.problems[key]=dict(at=max(bad,key=dt),classification=cls,score=score)
        problem=self.problems.get(key)
        if problem and cls=='good':
            recovery=[e for e in eligible if not e['payload']['partial'] and e['payload']['speed_drop_ratio']>=c['ratio_good']
                      and dt(e['event_time'])>dt(problem['at'])]
            if len(recovery)<c['k_recover'] or len({e['asset_id'] for e in recovery})<c['n_min_vehicles']:
                cls='unknown';score=None;reasons.add('independent_recovery_not_established')
                observed_class=problem['classification'];observed_score=problem['score']
            else:
                del self.problems[key]
        if not last_evidence and old and old['payload']['last_evidence_at']:
            last_evidence=old['payload']['last_evidence_at'];expires=old['payload']['expires_at']
            observed_class=old['payload']['last_observed_class'];observed_score=old['payload']['last_observed_rqi']
            confidence=old['payload']['confidence'] if as_of==old['event_time'] else 0
            stale=dt(as_of)>dt(expires) or confidence<c['evidence_conf_min']
        change='none' if old and old['payload']['class']==cls else ('cleared' if cls=='good' and old and old['payload']['last_observed_class'] in ('poor','degraded') else 'to_'+cls)
        payload=dict(rqi=score,**{'class':cls},confidence=confidence,confidence_kind='proposed_heuristic_not_probability',
            confidence_reason='speed_only_support_coverage_match_recency',freshness='stale' if stale else 'fresh' if score is not None else 'unknown',
            last_evidence_at=last_evidence,generated_at=now,expires_at=expires,
            last_observed_class=observed_class,last_observed_rqi=observed_score,state_change=change,
            evidence=dict(n_vehicles=n,n_passes=len(eligible),speed_drop_ratio=median([e['payload']['speed_drop_ratio'] for e in supported]) if n else None,
                baseline_kmh=median([e['payload']['journey_reference_speed_kmh'] for e in supported]) if n else None,
                density_vehicles_per_km=max(densities) if densities else None,traffic_source='explicit_segment_traffic' if sources else None,
                match_quality=quality,coverage=coverage,signal_completeness=1/3 if term is not None else 0),
            score_terms=dict(speed=term,vibration=None,tyre=None),available_weights=dict(speed=1 if term is not None else 0,vibration=0,tyre=0),
            pass_ids=sorted(e['payload']['pass_id'] for e in supported),stretch_id=None,stretch_reason='atomic_segment_only',
            reasons=sorted(reasons|{'proposed_speed_only_score','health_confirmation_unavailable'}))
        self.revisions[key]+=1
        source=dict(sim_run_id=key[0],segment_id=key[1],direction_id=key[2],geometry_version=ref['geometry_version'],
            event_time=as_of,ingested_at=now,event_id=ident(key,as_of))
        output=envelope('rqi_segment',source,payload,ident(key,'rqi'),now,c,self.revisions[key],
                        source_ids=sorted(set([e['event_id'] for e in supported]+sources))[:100] or [source['event_id']])
        self.last[key]=output
        return output

    def snapshot(self, scenario_now, now):
        """Age on explicit scenario clock for deterministic replays (not wall time)."""
        return [self.assess(key,scenario_now,now) for key in sorted(self.latest)
                if dt(scenario_now)>=dt(self.latest[key])]
